package desktop

import (
	"bufio"
	"context"
	"encoding/json"
	"encoding/xml"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"strings"
)

type kkWristTarget struct {
	Person  int32   `json:"dictKey" xml:"person,attr"`
	Path    string  `json:"guideObjectPath" xml:"path,attr"`
	Degrees float64 `json:"degrees" xml:"degrees,attr"`
}

type kkWristRequest struct {
	XMLName xml.Name        `json:"-" xml:"wrists"`
	ID      string          `json:"id" xml:"-"`
	Targets []kkWristTarget `json:"targets" xml:"track"`
}

// Existing tracks intentionally reach Studio so it can report the transaction's
// actual rollback. Invalid controllers never reach the queue.
func (s *kkScene) wristDraft(in kkWristRequest) ([]byte, int, error) {
	if !kkRunID.MatchString(in.ID) {
		return nil, 0, errors.New("任务 id 无效")
	}
	var query kkPreflight
	for _, target := range in.Targets {
		if target.Path != "cf_t_hand_R(work)" && target.Path != "cf_t_hand_L(work)" ||
			!(math.Abs(target.Degrees) <= 30 && float32(target.Degrees) != 0) {
			return nil, 0, errors.New("请选择左右腕控制器和非零、绝对值不超过 30 度的偏转")
		}
		query.Targets = append(query.Targets, kkRotationTarget{target.Person, target.Path})
	}
	result, err := s.preflight(query)
	if err != nil {
		return nil, 0, err
	}
	available := len(in.Targets)
	for i, check := range result["checks"].([]kkRotationCheck) {
		if len(check.Tracks) > 0 {
			available = min(available, i)
		} else if check.Blocked != "" {
			return nil, 0, errors.New(check.Blocked)
		}
	}
	data, err := xml.Marshal(in)
	return data, available, err
}

func (run kkStudio) addWrists(ctx context.Context, s *kkScene, in kkWristRequest) (kkObject, error) {
	draft, available, err := s.wristDraft(in)
	if err != nil {
		return nil, err
	}
	card, err := run.source(s)
	if err != nil {
		return nil, err
	}
	hash := kkHash(draft)
	folder, err := run.submit(ctx, s, in.ID, card, draft, s.hash, hash, nil)
	if err != nil {
		return nil, err
	}
	return run.wristReceipt(ctx, s, in, folder, hash, available)
}

type kkHandSnapshot struct {
	Guide               *int
	Input, Target, Bone []float64
}

// Compare rotations, since Unity can wrap an Euler component from 0 to 360.
func wristRestored(before, after []kkHandSnapshot) bool {
	if len(before) == 0 || len(before) != len(after) {
		return false
	}
	for i, a := range before {
		b := after[i]
		if a.Guide == nil || b.Guide == nil || *a.Guide != *b.Guide || len(a.Input) != 3 || len(b.Input) != 3 {
			return false
		}
		angle, err := kkRollbackAngle(kkRollbackGuide([3]float64(a.Input)), kkRollbackGuide([3]float64(b.Input)))
		if err != nil || angle >= .01 {
			return false
		}
		for _, pair := range [][2][]float64{{a.Target, b.Target}, {a.Bone, b.Bone}} {
			if len(pair[0]) != 4 || len(pair[1]) != 4 {
				return false
			}
			angle, err = kkRollbackAngle([4]float64(pair[0]), [4]float64(pair[1]))
			if err != nil || angle >= .01 {
				return false
			}
		}
	}
	return true
}

type kkWristEvent struct {
	Hands                                                                                     []kkHandSnapshot
	Hash                                                                                      *int
	Actor                                                                                     *int32
	Event, Stage, Assembly, Task, Session, Batch, Source, TimelineSHA256, DraftSHA256, SHA256 string
	PID, Objects, Tracks, Frame                                                               int
	Clock                                                                                     float64
	Empty, Playing                                                                            bool
	Selected                                                                                  json.RawMessage
	Person                                                                                    *int32
	Path, Status                                                                              string
	Degrees, Duration                                                                         float64
	Initial                                                                                   []float64
	Before, Added, Frames                                                                     int
	Restored, Protected                                                                       bool
}

func (run kkStudio) wristReceipt(ctx context.Context, s *kkScene, in kkWristRequest, folder, hash string, available int) (kkObject, error) {
	file, err := os.Open(filepath.Join(folder, "observations.jsonl"))
	if err != nil {
		return nil, err
	}
	defer file.Close()
	scanner := bufio.NewScanner(file)
	scanner.Buffer(nil, 4<<20)
	batch := filepath.Base(filepath.Dir(folder))
	var session, savedHash string
	var initial [][]float64
	var paused []kkHandSnapshot
	var registered []int
	var prev, final kkWristEvent
	var duration float64
	var sourceOK, clean, complete bool
	lines, frames, removed := 0, 0, 0
	before := len(s.tracks)
	invalid := errors.New("新增腕轨的执行记录不完整或与请求不符")
	for scanner.Scan() {
		lines++
		var event kkWristEvent
		if err := json.Unmarshal(scanner.Bytes(), &event); err != nil {
			return nil, fmt.Errorf("腕轨记录第 %d 行: %w", lines, err)
		}
		if complete || (clean && event.Event != "complete") || (lines > 2 && event.Session != session) {
			return nil, invalid
		}
		if lines == 1 {
			if event.Event != "build" || event.PID != run.PID || event.Assembly != run.Assembly || event.Batch != batch || event.Task != "rebind" ||
				event.Source != run.WristSource || event.TimelineSHA256 != s.hash || event.DraftSHA256 != hash {
				return nil, invalid
			}
			continue
		}
		if lines == 2 {
			if event.Event != "start" || event.PID != run.PID || event.Assembly != run.Assembly || event.Task != "rebind" || event.Session == "" {
				return nil, invalid
			}
			session = event.Session
			continue
		}
		if final.Status != "" && event.Event != "cleanup" && event.Event != "complete" {
			return nil, invalid
		}
		switch event.Event {
		case "failure", "cleanup_failure", "incomplete":
			return nil, errors.New("工作室执行中断，请检查隔离任务日志")
		case "persistence_card":
			switch event.Stage {
			case "source":
				if sourceOK || event.SHA256 != run.WristSource {
					return nil, invalid
				}
				sourceOK = true
			case "saved":
				if savedHash != "" || event.SHA256 == "" || frames == 0 {
					return nil, invalid
				}
				savedHash = event.SHA256
			default:
				return nil, invalid
			}
		case "wrist_paused":
			if !sourceOK || duration != 0 || event.Clock != .25 || event.Duration <= 1 || event.Tracks != before {
				return nil, invalid
			}
			duration = event.Duration
			paused = event.Hands
		case "registered":
			i := len(registered)
			if i != len(initial) || i >= available || event.Actor == nil || *event.Actor != in.Targets[i].Person || event.Hash == nil || event.Tracks != before+i+1 {
				return nil, invalid
			}
			registered = append(registered, *event.Hash)
		case "wrist_added":
			i := len(initial)
			if duration == 0 || frames != 0 || removed != 0 || i >= available || len(registered) != i+1 ||
				event.Person == nil || event.Tracks != before+i+1 {
				return nil, invalid
			}
			target := in.Targets[i]
			if *event.Person != target.Person || event.Path != target.Path || float32(event.Degrees) != float32(target.Degrees) || len(event.Initial) != 4 {
				return nil, invalid
			}
			initial = append(initial, event.Initial)
		case "wrist_frame":
			if removed != 0 || savedHash != "" || len(initial) != len(in.Targets) || !event.Playing || event.Tracks != before+len(initial) ||
				(frames == 0 && event.Clock >= .1) || (frames > 0 && (event.Frame != prev.Frame+1 || event.Clock <= prev.Clock)) {
				return nil, invalid
			}
			frames++
			prev = event
		case "wrist_removing":
			if removed >= len(initial) || event.Hash == nil || *event.Hash != registered[len(initial)-1-removed] || event.Tracks != before+len(initial)-removed {
				return nil, invalid
			}
			removed++
		case "wrist_result":
			if duration == 0 || event.Duration != duration || !event.Protected || event.Clock != .25 || event.Before != before ||
				event.Frames != frames || event.Added != len(initial) || event.Tracks != before+len(initial)-removed || event.Status == "" {
				return nil, invalid
			}
			final = event
		case "cleanup":
			if clean || final.Status == "" || !event.Empty || event.Playing || event.Objects != 0 || event.Tracks != 0 || string(event.Selected) != "0" {
				return nil, invalid
			}
			clean = true
		case "complete":
			if !clean {
				return nil, invalid
			}
			complete = true
		default:
			if strings.HasPrefix(event.Event, "wrist_") || event.Event == "build" || event.Event == "start" {
				return nil, invalid
			}
		}
	}
	if err := scanner.Err(); err != nil {
		return nil, err
	}
	if !complete || len(registered) != len(initial) {
		return nil, invalid
	}
	rec := kkObject{
		"id": in.ID, "batch": batch, "session": session, "sourceSHA256": run.WristSource,
		"timelineSHA256": s.hash, "draftSHA256": hash, "clean": true, "frames": frames,
		"added": len(initial), "removed": removed, "status": final.Status,
		"restored": final.Restored, "clock": final.Clock,
	}
	if final.Status == "saved" {
		if removed != 0 || final.Restored || frames < 3 || prev.Clock < 1 || prev.Clock >= 1.25 || savedHash == "" {
			return nil, invalid
		}
		saved, err := readStudioCard(ctx, folder, savedHash)
		if err != nil {
			return nil, err
		}
		count, err := s.checkWristSaved(ctx, saved, in.Targets, initial)
		if err != nil {
			return nil, err
		}
		rec["cardSHA256"], rec["keys"], rec["savedTimelineSHA256"] = savedHash, count, saved.hash
	} else {
		if !final.Restored || !wristRestored(paused, final.Hands) || removed != len(initial) || savedHash != "" {
			return nil, invalid
		}
		if _, err := os.Stat(filepath.Join(folder, "edited.png")); !os.IsNotExist(err) {
			return nil, invalid
		}
		switch final.Status {
		case "conflict":
			if available != len(initial) || available >= len(in.Targets) {
				return nil, invalid
			}
			rec["status"] = "rolled_back"
			rec["conflict"] = in.Targets[available]
		case "cancelled":
			if _, err := os.Stat(filepath.Join(folder, "cancel")); err != nil {
				return nil, invalid
			}
		default:
			return nil, invalid
		}
	}
	return rec, s.current()
}
