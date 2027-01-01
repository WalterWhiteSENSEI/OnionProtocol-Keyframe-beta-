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
	"path/filepath"
	"reflect"
	"regexp"
	"strconv"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// Only the offline research build with an explicitly prepared Studio run
// exposes the extra tools. The model never chooses a file or executable.
type kkRig struct {
	Key             int32
	Paths           []string
	Upper, Lower    [3]float64
	Inverse         [4][4]float64
	Wrist, Shoulder [3]float64
	Initial         [][4]float64
}

type kkCamera struct {
	Origin [3]float64
	View   [4][4]float64 `json:"world_to_camera"`
	FOV    float64
}

type kkShot struct {
	FollowKey *int32    `json:"followKey,omitempty"`
	Delta     []float64 `json:"worldDelta"`
	Pole      []float64 `json:"worldPole"`
	FOV       float64   `json:"fov"`
	Peak      float64   `json:"peak,omitempty"`
	Segments  int       `json:"segments,omitempty"`
}

type kkShotExecution struct {
	ID     string `json:"id"`
	Source string `json:"timelineSHA256"`
	Output string `json:"draftSHA256"`
	Shot   kkShot `json:"shot"`
}

type kkStudio struct {
	Camera       *kkCamera
	PairSource   string
	WristSource  string
	Rigs         []kkRig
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
	ID       string     `json:"id"`
	Source   string     `json:"timelineSHA256"`
	Output   string     `json:"draftSHA256"`
	Request  kkProposal `json:"request"`
	prepared *kkDraft
}

const jointSource = "5820ca4798986d8aa1c57be41067794fec65a6cf8f623ea9e6faee5af0d19e38"

func kkHash(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }

func (s *kkScene) studioRun() (kkStudio, bool) {
	dir := os.Getenv("KKAI_STUDIO_RUN")
	if dir == "" || !filepath.IsAbs(dir) {
		return kkStudio{}, false
	}
	work := filepath.Dir(dir)
	marker, err := os.ReadFile(filepath.Join(work, ".kkai-test"))
	if err != nil || string(marker) != "KKAI isolated Timeline study" {
		return kkStudio{}, false
	}
	raw, err := os.ReadFile(filepath.Join(dir, "run.json"))
	var run kkStudio
	if err != nil || json.Unmarshal(raw, &run) != nil || run.PID <= 0 || !regexp.MustCompile("^KkaiBatch[a-f0-9]{32}$").MatchString(run.Assembly) {
		return kkStudio{}, false
	}
	if run.WristSource != "" {
		if run.PairSource != "" || len(s.conflicts) != 0 {
			return kkStudio{}, false
		}
	} else if run.PairSource != "" {
		tracks := 5
		if run.Camera != nil {
			tracks = 7
		}
		if len(run.Rigs) != 2 || len(s.info.Objects) != 2 || len(s.tracks) != tracks || run.Rigs[0].Key >= run.Rigs[1].Key {
			return kkStudio{}, false
		}
	} else if len(s.tracks) != 3 || len(s.info.Objects) != 5 {
		return kkStudio{}, false
	}
	run.dir = dir
	if _, err := run.source(s); err != nil {
		return kkStudio{}, false
	}
	return run, true
}

func (s *kkScene) registerStudio(server *mcp.Server) {
	run, ok := s.studioRun()
	if !ok {
		return
	}
	if run.WristSource != "" {
		kkRegister(server, s, "kkai_add_wrists", "仅当明确要求执行时，在隔离工作室按人物 dictKey 新增 IK 腕轨。guideObjectPath 取 cf_t_hand_R(work) 或 cf_t_hand_L(work)，degrees 指定局部 X 轴偏转，非零且绝对值不超过30度。0、0.5、1秒三键，冲突整批撤回。同一 id 仅复读相同请求，重试请换 id。", func(ctx context.Context, in kkWristRequest) (any, error) {
			return run.addWrists(ctx, s, in)
		})
		return
	}
	if run.PairSource != "" {
		kkRegister(server, s, "kkai_shot", "两人右腕按世界位移 worldDelta、屈肘方向 worldPole 求解，目标 fov 为 20 至 50 度。可传 peak（0 至 1 秒之间）与 segments（每程 1 至 32 段），从起姿缓动到目标再返回。省略两者时使用中立卡单点模式。七轨卡可传 followKey 人物字典键，保持该人右腕的初始画面位置，省略则保持机位固定。", func(ctx context.Context, in kkShot) (any, error) { return run.shot(ctx, s, in) })
		kkRegister(server, s, "kkai_execute", "明确要求执行时，提交原 shot 参数、两个摘要和任务 id，隔离工作室实播双人肩肘与镜头轨并另存复查。", func(ctx context.Context, in kkShotExecution) (any, error) {
			draft, err := run.shot(ctx, s, in.Shot)
			if err != nil {
				return nil, err
			}
			result, err := run.execute(ctx, s, kkExecution{ID: in.ID, Source: in.Source, Output: in.Output, Request: draft.Request, prepared: &draft})
			if err != nil {
				return nil, err
			}
			wrists, ok := result["wrists"].([][3]float64)
			if !ok || len(wrists) != len(run.Rigs) {
				return nil, errors.New("缺少双人腕位回执")
			}
			var errorsU [2]float64
			for i, rig := range run.Rigs {
				for j, d := range in.Shot.Delta {
					errorsU[i] = math.Hypot(errorsU[i], wrists[i][j]-rig.Wrist[j]-d)
				}
				if errorsU[i] > 1e-5 {
					return nil, fmt.Errorf("人物 %d 的右腕偏离目标 %.8g U", rig.Key, errorsU[i])
				}
			}
			result["errorsU"] = errorsU
			return result, nil
		})
		return
	}
	kkRegister(server, s, "kkai_wrist", "联合实验卡原点人物右腕。传肩父系中相对中立位的三维位移 delta 和屈肘方向 pole，C++ 逆解生成 0.5 秒肩肘双键草稿。", func(ctx context.Context, in kkWrist) (any, error) {
		return run.solve(ctx, s, in)
	})
	kkRegister(server, s, "kkai_execute", "仅在明确要求实机执行时使用。传本次草稿的 request、timelineSHA256、draftSHA256 和唯一任务 id，隔离工作室播放原点人物的右肩肘双键，另存并复读。重复 id 只返回同一结果。", func(ctx context.Context, in kkExecution) (any, error) {
		return run.execute(ctx, s, in)
	})
}

func (run kkStudio) sourceHash() string {
	if run.WristSource != "" {
		return run.WristSource
	}
	if run.PairSource != "" {
		return run.PairSource
	}
	return jointSource
}

func (run kkStudio) source(s *kkScene) ([]byte, error) {
	ready, err := os.ReadFile(filepath.Join(filepath.Dir(run.dir), "ready"))
	if err != nil || string(ready) != strconv.Itoa(run.PID) {
		return nil, errors.New("工作室会话已变化")
	}
	data, err := os.ReadFile(s.info.Path)
	if err != nil || kkHash(data) != run.sourceHash() {
		return nil, errors.New("场景卡与准备工作室时的来源不一致")
	}
	return data, nil
}

func (run kkStudio) solve(ctx context.Context, s *kkScene, in kkWrist) (kkDraft, error) {
	var empty kkDraft
	if len(in.Delta) != 3 || len(in.Pole) != 3 {
		return empty, errors.New("需要三维位移和屈肘方向")
	}
	rotations, err := run.rotations(ctx, run.Upper, run.Lower, in.Delta, in.Pole)
	if err != nil {
		return empty, err
	}
	var proposal kkProposal
	for j, q := range rotations {
		proposal.Changes = append(proposal.Changes, kkEdit{Track: j + 1, Key: 16, Values: q})
	}
	draft, _, err := s.draft(ctx, proposal)
	return draft, err
}

func (run kkStudio) rotations(ctx context.Context, upper, lower [3]float64, delta, pole []float64) ([][]float64, error) {
	rig := kkRig{Upper: upper, Lower: lower}
	poses, err := run.solveBatch(ctx, rig, delta, pole, []float64{0, 1})
	if err != nil {
		return nil, err
	}
	return poses[1], nil
}

// Transform directions only. The shoulder parent includes position and scale.
func (rig kkRig) local(v []float64) []float64 {
	out := make([]float64, 3)
	for i := range out {
		for j, x := range v {
			out[i] += rig.Inverse[i][j] * x
		}
	}
	return out
}

func (run kkStudio) shot(ctx context.Context, s *kkScene, in kkShot) (kkDraft, error) {
	var empty kkDraft
	if len(in.Delta) != 3 || len(in.Pole) != 3 || in.FOV < 20 || in.FOV > 50 {
		return empty, errors.New("请传三维位移、屈肘方向和 20 至 50 度视角")
	}
	if in.FollowKey != nil && run.Camera == nil {
		return empty, errors.New("跟随人物与镜头标定卡不匹配")
	}
	if in.Peak != 0 || in.Segments != 0 || in.FollowKey != nil {
		return run.motionDraft(ctx, s, in)
	}
	if len(run.Rigs[0].Initial) != 0 || len(run.Rigs[1].Initial) != 0 {
		return empty, errors.New("已有起姿需要提供 peak 和 segments")
	}
	targets := make(map[kkTrackID][]float64)
	for _, rig := range run.Rigs {
		if len(rig.Paths) != 3 {
			return empty, errors.New("标定路径不完整")
		}
		rotations, err := run.rotations(ctx, rig.Upper, rig.Lower, rig.local(in.Delta), rig.local(in.Pole))
		if err != nil {
			return empty, err
		}
		for j, q := range rotations {
			targets[kkTrackID{rig.Key, rig.Paths[j]}] = q
		}
	}
	targets[kkFOV] = []float64{in.FOV}
	var proposal kkProposal
	for _, t := range s.tracks {
		id, err := s.trackID(t)
		if err != nil || targets[id] == nil || t.Keys != 3 {
			return empty, errors.New("标定对象、路径或镜头不匹配")
		}
		proposal.Changes = append(proposal.Changes, kkEdit{Track: t.Index, Key: 1, Values: targets[id]})
		delete(targets, id)
	}
	draft, _, err := s.draft(ctx, proposal)
	if err != nil {
		return empty, err
	}
	for _, change := range draft.Changes {
		if change.Time != "0.5" || reflect.DeepEqual(change.Before, change.After) {
			return empty, errors.New("需同时改变五轨的中点键")
		}
	}
	return draft, nil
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
	var draft kkDraft
	var xml []byte
	if in.prepared != nil && in.prepared.Motion != nil {
		draft = *in.prepared
		xml = draft.xml
	} else {
		draft, xml, err = s.draft(ctx, in.Request)
		if err != nil {
			return nil, err
		}
	}
	if draft.Source != in.Source || draft.Output != in.Output {
		return nil, errors.New("草稿或原轨道摘要已变化")
	}
	if run.PairSource != "" {
		if draft.Motion == nil && len(draft.Changes) != 5 {
			return nil, errors.New("缺少双人或相机键")
		}
	} else {
		if len(draft.Changes) != 2 {
			return nil, errors.New("肩肘草稿不完整")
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
	}
	if err = ctx.Err(); err != nil {
		return nil, err
	}
	folder, err := run.submit(ctx, s, in.ID, card, xml, draft.Source, draft.Output, draft.Motion)
	if err != nil {
		return nil, err
	}
	result, err := run.readback(ctx, s, draft, folder)
	if err != nil {
		return nil, err
	}
	result["id"] = in.ID
	result["batch"] = filepath.Base(filepath.Dir(folder))
	return result, nil
}

func (run kkStudio) submit(ctx context.Context, s *kkScene, id string, card, xml []byte, sourceHash, outputHash string, motion *kkShot) (string, error) {
	// Bind a caller-supplied id to one draft in this prepared run. The queue
	// becomes visible only after the request and all input files are complete.
	batch := "desktop-" + run.Assembly + "-" + id
	root := filepath.Join(filepath.Dir(run.dir), "jobs", batch)
	folder := filepath.Join(root, "rebind")
	if _, err := os.Stat(root); err == nil {
		prior, e := os.ReadFile(filepath.Join(folder, "draft.xml"))
		if e != nil || !bytes.Equal(prior, xml) {
			return "", errors.New("同一 id 已用于其他草稿或任务仍在准备")
		}
		if _, e = os.Stat(root + ".done"); e != nil {
			return "", errors.New("已有任务未完成，请稍后用原 id 查询")
		}
	} else if !os.IsNotExist(err) {
		return "", err
	} else {
		probe, err := os.ReadFile(filepath.Join(run.dir, "probe.dll"))
		if err != nil || kkHash(probe) != run.SHA256["probe.dll"] {
			return "", errors.New("探针校验失败")
		}
		tmp, err := os.MkdirTemp(filepath.Dir(root), ".preparing-")
		if err != nil {
			return "", err
		}
		defer os.RemoveAll(tmp)
		if err = os.Mkdir(filepath.Join(tmp, "rebind"), 0700); err != nil {
			return "", err
		}
		build, err := json.Marshal(kkObject{"event": "build", "pid": run.PID, "assembly": run.Assembly, "hashes": run.SHA256,
			"task": "rebind", "batch": batch, "source": run.sourceHash(), "timelineSHA256": sourceHash, "draftSHA256": outputHash})
		if err != nil {
			return "", err
		}
		inputs := map[string][]byte{
			"probe.dll": probe, "tasks.txt": []byte("rebind"), "rebind/source.png": card,
			"rebind/draft.xml": xml, "rebind/observations.jsonl": append(build, '\n'),
		}
		if run.WristSource != "" {
			inputs["rebind/add-wrists"] = nil
		} else if run.PairSource != "" {
			inputs["rebind/pair"] = nil
			if motion != nil {
				inputs["rebind/motion"] = []byte(singleText(motion.Peak))
				if run.Camera != nil {
					inputs["rebind/follow"] = nil
				}
			}
		}
		for name, data := range inputs {
			if err = os.WriteFile(filepath.Join(tmp, name), data, 0600); err != nil {
				return "", err
			}
		}
		if err = s.current(); err != nil {
			return "", err
		}
		if err = ctx.Err(); err != nil {
			return "", err
		}
		if err = os.Rename(tmp, root); err != nil {
			return "", errors.New("任务目录发布失败，请用原 id 重试")
		}
		if err = os.WriteFile(root+".ready", nil, 0600); err != nil {
			if moveErr := os.Rename(root, tmp); moveErr != nil {
				return "", errors.Join(err, moveErr)
			}
			return "", err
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
				return "", errors.New("工作室重启，任务中断")
			}
			select {
			case <-ctx.Done():
				if err := os.WriteFile(filepath.Join(folder, "cancel"), nil, 0600); err != nil {
					return "", err
				}
				return "", ctx.Err()
			case <-ticker.C:
			}
		}
	}
	return folder, nil
}

// A saved card may enumerate the same tracks in a different order.
type kkTrackID struct {
	person int32
	path   string
}

var kkFOV = kkTrackID{-1, "cameraFOV"}
var kkOrigin = kkTrackID{-1, "cameraOPos"}
var kkRotation = kkTrackID{-1, "cameraORot"}

func (s *kkScene) trackID(t kkTrack) (kkTrackID, error) {
	if t.Reason == "" && t.Owner == "Timeline" && t.Enabled {
		if t.Target == nil {
			switch t.Model {
			case kkFOV.path, kkOrigin.path, kkRotation.path:
				return kkTrackID{-1, t.Model}, nil
			}
		}
		if t.Target != nil && t.Model == "guideObjectRot" && t.Parameters["guideObjectPath"] != "" {
			return kkTrackID{s.info.Objects[*t.Target].DictionaryKey, t.Parameters["guideObjectPath"]}, nil
		}
	}
	return kkTrackID{}, errors.New("轨道不可绑定")
}

func (s *kkScene) boundTracks(ctx context.Context) (map[kkTrackID][]kkKey, error) {
	result := make(map[kkTrackID][]kkKey)
	for _, t := range s.tracks {
		id, err := s.trackID(t)
		if err != nil {
			return nil, err
		}
		if result[id] != nil {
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
	if len(saved.info.Objects) != len(s.info.Objects) || len(saved.tracks) != len(s.tracks) {
		return 0, errors.New("另存对象或轨数变化")
	}
	expected := draft.expected
	if draft.Motion == nil {
		original, err := s.boundTracks(ctx)
		if err != nil {
			return 0, err
		}
		expected = original
		for _, edit := range draft.Changes {
			id, err := s.trackID(edit.Track)
			if err != nil {
				return 0, err
			}
			for j, ch := range edit.Track.Channels {
				expected[id][edit.Key].Fields[ch] = edit.After[j]
			}
		}
	}
	actual, err := saved.boundTracks(ctx)
	if err != nil {
		return 0, err
	}
	if len(expected) != len(actual) {
		return 0, errors.New("另存轨道集合不符")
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
	Clock, Real, FOV                                                                          float64
	Wrists                                                                                    [][3]float64
	Pixel                                                                                     [3]float64
	SecondPixel                                                                               [3]float64 `json:"second_pixel"`
	Origin                                                                                    []float64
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
	var original, edited, prev, reloaded kkObservation
	var started, finished, drift, maxDriftPx float64
	follow := draft.Motion != nil && draft.Motion.FollowKey != nil
	followSecond := follow && *draft.Motion.FollowKey == run.Rigs[1].Key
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
		case "build", "start", "failure", "cleanup_failure", "incomplete", "persistence_card", "desktop_frame", "reload_pose", "cleanup", "complete":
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
				r.Batch != filepath.Base(filepath.Dir(folder)) || r.Source != run.sourceHash() ||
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
		if follow && (r.Event == "desktop_frame" || r.Event == "reload_pose") {
			if len(r.Origin) != 3 {
				return nil, errors.New("缺少镜头原点")
			}
			if r.Stage != "original" {
				ref, current := original.Pixel, r.Pixel
				if followSecond {
					ref, current = original.SecondPixel, r.SecondPixel
				}
				if ref[2] <= 0 || current[2] <= 0 {
					return nil, errors.New("跟随目标位于镜头后方")
				}
				maxDriftPx = math.Max(maxDriftPx, math.Hypot(current[0]-ref[0], current[1]-ref[1]))
			}
		}
		switch r.Event {
		case "failure", "cleanup_failure", "incomplete":
			return nil, errors.New("工作室任务失败或取消，请检查隔离实验记录")
		case "persistence_card":
			if r.Stage == "source" {
				sourceChecked = r.SHA256 == run.sourceHash()
			}
			if r.Stage == "saved" {
				cardHash = r.SHA256
			}
		case "reload_pose":
			reloaded = r
		case "desktop_frame":
			if !r.Active || r.Tracks != len(s.tracks) || len(r.Wrists) != 2 || r.Camera == 0 {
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
	peak := 0.5
	if draft.Motion != nil {
		peak = draft.Motion.Peak
		if reloaded.Stage != "reloaded" || !reloaded.Active || reloaded.Tracks != len(s.tracks) || len(reloaded.Wrists) != 2 || float32(reloaded.Clock) != float32(peak) || math.Abs(reloaded.FOV-edited.FOV) > .001 || len(edited.Wrists) != 2 {
			return nil, errors.New("原生重载姿态或镜头回执缺失")
		}
		for i, hand := range reloaded.Wrists {
			for j, x := range hand {
				if math.Abs(x-edited.Wrists[i][j]) > 1e-5 {
					return nil, errors.New("原生重载后腕位变化")
				}
			}
		}
	}
	if last != "complete" || !clean || !sourceChecked || float32(original.Clock) != float32(peak) || float32(edited.Clock) != float32(peak) ||
		frames < 3 || prev.Clock < 1 || prev.Clock >= 1.25 || (run.PairSource == "" && drift > 1e-5) {
		return nil, errors.New("实机回执不完整或旁观人物漂移")
	}
	saved, err := readStudioCard(ctx, folder, cardHash)
	if err != nil {
		return nil, err
	}
	count, err := s.checkSaved(ctx, saved, draft)
	if err != nil {
		return nil, err
	}
	result := kkObject{"session": session, "timelineSHA256": draft.Source, "draftSHA256": draft.Output,
		"sourceSHA256": run.sourceHash(), "cardSHA256": cardHash, "savedTimelineSHA256": saved.hash,
		"keys": count, "frames": frames, "clean": clean, "camera": original.Camera,
		"original": original.Wrists[0], "edited": edited.Wrists[0], "pixel": edited.Pixel,
		"studioMs": math.Round((finished - started) * 1000)}
	if run.PairSource == "" {
		result["peerDrift"] = drift
	} else {
		for _, change := range draft.Changes {
			if change.Track.Model == "cameraFOV" && change.Time == singleText(peak) {
				want, _ := strconv.ParseFloat(change.After[0], 32)
				if math.Abs(edited.FOV-want) > .001 {
					return nil, errors.New("相机视角与草稿不符")
				}
			}
		}
		if draft.Motion != nil {
			result["peak"] = peak
			result["reloaded"] = true
			if follow {
				result["followKey"] = *draft.Motion.FollowKey
				result["maxDriftPx"] = maxDriftPx
			}
		}
		result["wrists"] = edited.Wrists
		result["fov"] = edited.FOV
	}
	return result, nil
}

func readStudioCard(ctx context.Context, folder, cardHash string) (*kkScene, error) {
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
	return newKKScene(ctx, info)
}
