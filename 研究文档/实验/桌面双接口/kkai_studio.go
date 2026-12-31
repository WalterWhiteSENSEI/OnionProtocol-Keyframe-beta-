package desktop

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"regexp"
	"strconv"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// Only the offline research build with an explicitly prepared Studio run
// exposes the extra tools. The model never chooses a file or executable.
type kkStudio struct {
	PID          int
	Assembly     string
	SHA256       map[string]string `json:"hashes"`
	Upper, Lower [3]float64
	dir          string
}

type kkWrist struct {
	Delta []float64 `json:"delta"`
	Pole  []float64 `json:"pole"`
}

type kkExecution struct {
	ID      string     `json:"id"`
	Source  string     `json:"timelineSHA256"`
	Output  string     `json:"draftSHA256"`
	Request kkProposal `json:"request"`
}

const jointSource = "5820ca4798986d8aa1c57be41067794fec65a6cf8f623ea9e6faee5af0d19e38"

func kkHash(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }

func (s *kkScene) registerStudio(server *mcp.Server) {
	dir := os.Getenv("KKAI_STUDIO_RUN")
	if dir == "" || !filepath.IsAbs(dir) || len(s.tracks) != 3 || len(s.info.Objects) != 5 {
		return
	}
	work := filepath.Dir(dir)
	marker, err := os.ReadFile(filepath.Join(work, ".kkai-test"))
	if err != nil || string(marker) != "KKAI isolated Timeline study" {
		return
	}
	raw, err := os.ReadFile(filepath.Join(dir, "run.json"))
	var run kkStudio
	if err != nil || json.Unmarshal(raw, &run) != nil || run.PID <= 0 || !regexp.MustCompile("^KkaiBatch[a-f0-9]{32}$").MatchString(run.Assembly) {
		return
	}
	run.dir = dir
	if _, err := run.source(s); err != nil {
		return
	}
	kkRegister(server, s, "kkai_wrist", "联合实验卡原点人物右腕。传肩父系中相对中立位的三维位移 delta 和屈肘方向 pole，C++ 逆解生成 0.5 秒肩肘双键草稿。", func(ctx context.Context, in kkWrist) (any, error) {
		return run.solve(ctx, s, in)
	})
	kkRegister(server, s, "kkai_execute", "仅在明确要求实机执行时使用。传本次草稿的 request、timelineSHA256、draftSHA256 和唯一任务 id，隔离工作室播放原点人物的右肩肘双键，另存并复读。重复 id 只返回同一结果。", func(ctx context.Context, in kkExecution) (any, error) {
		return run.execute(ctx, s, in)
	})
}

func (run kkStudio) source(s *kkScene) ([]byte, error) {
	ready, err := os.ReadFile(filepath.Join(filepath.Dir(run.dir), "ready"))
	if err != nil || string(ready) != strconv.Itoa(run.PID) {
		return nil, errors.New("工作室会话已变化")
	}
	data, err := os.ReadFile(s.info.Path)
	if err != nil || kkHash(data) != jointSource {
		return nil, errors.New("需要原始联合标定卡")
	}
	return data, nil
}

func (run kkStudio) solve(ctx context.Context, s *kkScene, in kkWrist) (kkDraft, error) {
	var empty kkDraft
	if len(in.Delta) != 3 || len(in.Pole) != 3 {
		return empty, errors.New("需要三维位移和屈肘方向")
	}
	path := filepath.Join(run.dir, "arm.exe")
	binary, err := os.ReadFile(path)
	if err != nil || kkHash(binary) != run.SHA256["arm.exe"] {
		return empty, errors.New("求解器校验失败")
	}
	var input strings.Builder
	for _, vec := range [][]float64{run.Upper[:], run.Lower[:], in.Pole} {
		for _, v := range vec {
			fmt.Fprintf(&input, "%.17g ", v)
		}
	}
	// Solve the reference and requested endpoint together using the existing ARM3 protocol.
	input.WriteString("\n2")
	for _, weight := range []float64{0, 1} {
		for j, d := range in.Delta {
			fmt.Fprintf(&input, " %.17g", run.Upper[j]+run.Lower[j]+weight*d)
		}
	}
	input.WriteByte('\n')
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, path, "--spatial")
	cmd.Stdin = strings.NewReader(input.String())
	out, err := cmd.Output()
	fields := strings.Fields(string(out))
	if err != nil || len(fields) != 18 || fields[0] != "READY" || fields[1] != "2" {
		return empty, errors.New("三维目标不可达、超角限或求解器输出无效")
	}
	var proposal kkProposal
	for j := 0; j < 2; j++ {
		q := make([]float64, 4)
		for i := range q {
			q[i], err = strconv.ParseFloat(fields[10+j*4+i], 64)
			if err != nil {
				return empty, err
			}
		}
		proposal.Changes = append(proposal.Changes, kkEdit{Track: j + 1, Key: 16, Values: q})
	}
	draft, _, err := s.draft(ctx, proposal)
	return draft, err
}

var kkRunID = regexp.MustCompile("^[a-z0-9][a-z0-9_-]{0,47}$")

func (run kkStudio) execute(ctx context.Context, s *kkScene, in kkExecution) (kkObject, error) {
	if !kkRunID.MatchString(in.ID) {
		return nil, errors.New("任务 id 仅允许小写字母、数字、下划线及连字符")
	}
	card, err := run.source(s)
	if err != nil {
		return nil, err
	}
	draft, xml, err := s.draft(ctx, in.Request)
	if err != nil {
		return nil, err
	}
	if draft.Source != in.Source || draft.Output != in.Output || len(draft.Changes) != 2 {
		return nil, errors.New("过期或不完整的肩肘草稿")
	}
	for j, change := range draft.Changes {
		if change.Track.Index != j+1 || change.Track.Target == nil || *change.Track.Target != 4 ||
			change.Key != 16 || change.Track.Model != "guideObjectRot" || reflect.DeepEqual(change.Before, change.After) {
			return nil, errors.New("仅支持原点人物第 16 号肩肘键和 30 度以内的旋转")
		}
	}
	for _, edit := range in.Request.Changes {
		if math.Abs(edit.Values[3]) < math.Cos(math.Pi/12)-1e-6 {
			return nil, errors.New("肩肘旋转超过 30 度")
		}
	}
	if err = ctx.Err(); err != nil {
		return nil, err
	}
	// Bind a caller-supplied id to one draft in this prepared run. The queue
	// becomes visible only after the request and all input files are complete.
	batch := "desktop-" + run.Assembly + "-" + in.ID
	root := filepath.Join(filepath.Dir(run.dir), "jobs", batch)
	folder := filepath.Join(root, "rebind")
	if _, err = os.Stat(root); err == nil {
		prior, e := os.ReadFile(filepath.Join(folder, "draft.xml"))
		if e != nil || !bytes.Equal(prior, xml) {
			return nil, errors.New("同一 id 已用于其他草稿或任务仍在准备")
		}
		if _, e = os.Stat(root + ".done"); e != nil {
			return nil, errors.New("已有任务未完成，请稍后用原 id 查询")
		}
	} else if !os.IsNotExist(err) {
		return nil, err
	} else {
		probe, err := os.ReadFile(filepath.Join(run.dir, "probe.dll"))
		if err != nil || kkHash(probe) != run.SHA256["probe.dll"] {
			return nil, errors.New("探针校验失败")
		}
		tmp, err := os.MkdirTemp(filepath.Dir(root), ".preparing-")
		if err != nil {
			return nil, err
		}
		defer os.RemoveAll(tmp)
		if err = os.Mkdir(filepath.Join(tmp, "rebind"), 0700); err != nil {
			return nil, err
		}
		build, err := json.Marshal(kkObject{"event": "build", "pid": run.PID, "assembly": run.Assembly, "hashes": run.SHA256,
			"task": "rebind", "batch": batch, "source": jointSource, "timelineSHA256": draft.Source, "draftSHA256": draft.Output})
		if err != nil {
			return nil, err
		}
		for name, data := range map[string][]byte{
			"probe.dll": probe, "tasks.txt": []byte("rebind"), "rebind/source.png": card,
			"rebind/draft.xml": xml, "rebind/observations.jsonl": append(build, '\n'),
		} {
			if err = os.WriteFile(filepath.Join(tmp, name), data, 0600); err != nil {
				return nil, err
			}
		}
		if err = s.current(); err != nil {
			return nil, err
		}
		if err = ctx.Err(); err != nil {
			return nil, err
		}
		if err = os.Rename(tmp, root); err != nil {
			return nil, errors.New("任务目录发布失败，请用原 id 重试")
		}
		if err = os.WriteFile(root+".ready", nil, 0600); err != nil {
			if moveErr := os.Rename(root, tmp); moveErr != nil {
				return nil, errors.Join(err, moveErr)
			}
			return nil, err
		}
		ctx, cancel := context.WithTimeout(ctx, 90*time.Second)
		defer cancel()
		ticker := time.NewTicker(80 * time.Millisecond)
		defer ticker.Stop()
		for {
			if _, e := os.Stat(root + ".done"); e == nil {
				break
			}
			if _, e := os.Stat(root + ".interrupted"); e == nil {
				return nil, errors.New("工作室重启，任务中断")
			}
			select {
			case <-ctx.Done():
				if err := os.WriteFile(filepath.Join(folder, "cancel"), nil, 0600); err != nil {
					return nil, err
				}
				return nil, ctx.Err()
			case <-ticker.C:
			}
		}
	}
	result, err := run.readback(ctx, s, draft, folder)
	if err != nil {
		return nil, err
	}
	result["id"] = in.ID
	result["batch"] = batch
	return result, nil
}

// A saved card may enumerate the same three tracks in a different order.
type kkTrackID struct {
	person int32
	path   string
}

func (s *kkScene) armTracks(ctx context.Context) (map[kkTrackID][]kkKey, error) {
	if len(s.info.Objects) != 5 || len(s.tracks) != 3 {
		return nil, errors.New("联合卡对象或轨道数量不符")
	}
	result := make(map[kkTrackID][]kkKey)
	for _, t := range s.tracks {
		if t.Target == nil || t.Reason != "" || t.Owner != "Timeline" || t.Model != "guideObjectRot" || !t.Enabled {
			return nil, errors.New("另存轨道不可绑定")
		}
		id := kkTrackID{s.info.Objects[*t.Target].DictionaryKey, t.Parameters["guideObjectPath"]}
		if id.path == "" || result[id] != nil {
			return nil, errors.New("控制器路径缺失或重复")
		}
		keys, err := s.keys(ctx, t, 0, t.Keys+1)
		if err != nil {
			return nil, err
		}
		result[id] = keys
	}
	return result, nil
}

func sameSingles(a, b map[string]string) bool {
	if len(a) != len(b) {
		return false
	}
	for key, raw := range a {
		x, err := strconv.ParseFloat(raw, 32)
		y, e := strconv.ParseFloat(b[key], 32)
		if err != nil || e != nil || x != y {
			return false
		}
	}
	return true
}

func (s *kkScene) checkSaved(ctx context.Context, saved *kkScene, draft kkDraft) (int, error) {
	expected, err := s.armTracks(ctx)
	if err != nil {
		return 0, err
	}
	actual, err := saved.armTracks(ctx)
	if err != nil {
		return 0, err
	}
	for _, edit := range draft.Changes {
		id := kkTrackID{s.info.Objects[*edit.Track.Target].DictionaryKey, edit.Track.Parameters["guideObjectPath"]}
		for j, ch := range edit.Track.Channels {
			expected[id][edit.Key].Fields[ch] = edit.After[j]
		}
	}
	count := 0
	for id, keys := range expected {
		if len(actual[id]) != len(keys) {
			return 0, fmt.Errorf("另存人物 %d 路径 %s 键数不符", id.person, id.path)
		}
		for j, k := range keys {
			got := actual[id][j]
			if !sameSingles(k.Fields, got.Fields) || len(k.Curves) != len(got.Curves) {
				return 0, fmt.Errorf("另存人物 %d 路径 %s 第 %d 键不符", id.person, id.path, j)
			}
			for n, c := range k.Curves {
				if !sameSingles(c, got.Curves[n]) {
					return 0, errors.New("另存曲线不符")
				}
			}
			count++
		}
	}
	return count, nil
}

type kkObservation struct {
	Event, Stage, Assembly, Task, Session, Batch, Source, TimelineSHA256, DraftSHA256, SHA256 string
	PID, Objects, Selected, Tracks, Frame, Camera                                             int
	Empty, Playing, Active                                                                    bool
	Clock, Real                                                                               float64
	Wrists                                                                                    [][3]float64
	Pixel                                                                                     [3]float64
}

func (run kkStudio) readback(ctx context.Context, s *kkScene, draft kkDraft, folder string) (kkObject, error) {
	log, err := os.Open(filepath.Join(folder, "observations.jsonl"))
	if err != nil {
		return nil, err
	}
	defer log.Close()
	scanner := bufio.NewScanner(log)
	scanner.Buffer(nil, 1<<20)
	var session, cardHash, last string
	var original, edited, prev kkObservation
	var started, finished, drift float64
	var frames, lines int
	var clean, sourceChecked bool
	for scanner.Scan() {
		// The mixed scene snapshots use arrays for fields such as tracks.
		// Only decode the numeric receipt fields on their own event types.
		var header struct{ Event, Session string }
		if err = json.Unmarshal(scanner.Bytes(), &header); err != nil {
			return nil, err
		}
		if lines >= 2 && header.Session != session {
			return nil, errors.New("实机记录会话不一致")
		}
		lines++
		last = header.Event
		switch header.Event {
		case "build", "start", "failure", "cleanup_failure", "incomplete", "persistence_card", "desktop_frame", "cleanup", "complete":
		default:
			if lines <= 2 {
				return nil, errors.New("缺少任务或启动记录")
			}
			continue
		}
		var r kkObservation
		if err = json.Unmarshal(scanner.Bytes(), &r); err != nil {
			return nil, err
		}
		if lines == 1 {
			if r.Event != "build" || r.PID != run.PID || r.Assembly != run.Assembly || r.Task != "rebind" ||
				r.Batch != filepath.Base(filepath.Dir(folder)) || r.Source != jointSource ||
				r.TimelineSHA256 != draft.Source || r.DraftSHA256 != draft.Output {
				return nil, errors.New("任务与草稿不匹配")
			}
			continue
		}
		if lines == 2 {
			if r.Event != "start" || r.PID != run.PID || r.Assembly != run.Assembly || r.Task != "rebind" || r.Session == "" {
				return nil, errors.New("工作室进程或探针不匹配")
			}
			session, started = r.Session, r.Real
		}
		switch r.Event {
		case "failure", "cleanup_failure", "incomplete":
			return nil, errors.New("工作室任务失败或取消，请检查隔离实验记录")
		case "persistence_card":
			if r.Stage == "source" {
				sourceChecked = r.SHA256 == jointSource
			}
			if r.Stage == "saved" {
				cardHash = r.SHA256
			}
		case "desktop_frame":
			if !r.Active || r.Tracks != 3 || len(r.Wrists) != 2 || r.Camera == 0 {
				return nil, errors.New("相机、腕位或轨道读回异常")
			}
			if r.Stage == "original" {
				original = r
			}
			if original.Camera != r.Camera {
				return nil, errors.New("主相机变化")
			}
			a, b := original.Wrists[1], r.Wrists[1]
			drift = math.Max(drift, math.Hypot(math.Hypot(a[0]-b[0], a[1]-b[1]), a[2]-b[2]))
			if r.Stage == "edited" {
				edited = r
			}
			if r.Stage == "playing" {
				if !r.Playing || (frames == 0 && r.Clock >= .1) || (frames > 0 && (prev.Frame+1 != r.Frame || prev.Clock >= r.Clock)) {
					return nil, errors.New("实播帧不连续")
				}
				frames++
				prev = r
			}
		case "cleanup":
			clean = r.Empty && !r.Playing && r.Objects == 0 && r.Tracks == 0 && r.Selected == 0
		case "complete":
			finished = r.Real
		}
	}
	if err = scanner.Err(); err != nil {
		return nil, err
	}
	if last != "complete" || !clean || !sourceChecked || original.Clock != .5 || edited.Clock != .5 ||
		frames < 3 || prev.Clock < 1 || prev.Clock >= 1.25 || drift > 1e-5 {
		return nil, errors.New("实机回执不完整或旁观人物漂移")
	}
	path := filepath.Join(folder, "edited.png")
	data, err := os.ReadFile(path)
	if err != nil || kkHash(data) != cardHash {
		return nil, errors.New("另存卡校验失败")
	}
	app := &App{}
	view, err := app.SceneAnalyze(path)
	if err != nil {
		return nil, err
	}
	info, err := app.sceneResult(view.ID)
	if err != nil {
		return nil, err
	}
	saved, err := newKKScene(ctx, info)
	if err != nil {
		return nil, err
	}
	count, err := s.checkSaved(ctx, saved, draft)
	if err != nil {
		return nil, err
	}
	return kkObject{"session": session, "timelineSHA256": draft.Source, "draftSHA256": draft.Output,
		"sourceSHA256": jointSource, "cardSHA256": cardHash, "savedTimelineSHA256": saved.hash,
		"keys": count, "frames": frames, "clean": clean, "peerDrift": drift, "camera": original.Camera,
		"original": original.Wrists[0], "edited": edited.Wrists[0], "pixel": edited.Pixel,
		"studioMs": math.Round((finished - started) * 1000)}, nil
}
