package desktop

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"slices"
	"strings"
)

// kkRollbackReceipt recomputes the duo wrist-conflict receipts from the raw
// event log. The summary files are deliberately not used as evidence.
func kkRollbackReceipt(r io.Reader, cardSHA256 string) (kkObject, error) {
	if !kkRollbackHash(cardSHA256) {
		return nil, errors.New("卡 SHA-256 无效")
	}
	log, err := kkRollbackRead(r)
	if err != nil {
		return nil, err
	}
	if err := kkRollbackCheck(log, cardSHA256); err != nil {
		return nil, err
	}
	return kkObject{
		"session":       log.Start.Session,
		"cardSHA256":    cardSHA256,
		"rolledBack":    log.RolledBack,
		"pausedSamples": log.PausedSamples,
	}, nil
}

type kkRollbackEnvelope struct {
	Event   string
	Stage   string
	Mode    string
	Session string
	Frame   int
}

type kkRollbackBuild struct {
	Study      string
	Experiment string
	Task       string
	Assembly   string
	PID        int
}

type kkRollbackStart struct {
	Session  string
	Assembly string
	Task     string
	PID      int
}

type kkRollbackPreset struct {
	Name string
	Key  int
}

type kkRollbackState struct {
	Frame    int
	Clock    float64
	Duration float64
	Playing  bool
	Empty    bool
	Objects  int
	Tracks   int
	Selected int
}

type kkRollbackCard struct {
	Stage  string
	Name   string
	SHA256 string
	Bytes  int
	Frame  int
}

type kkRollbackRequest struct {
	Selected bool
	Guide    int
	Frame    int
}

type kkRollbackRegistered struct {
	Actor  int
	Guide  int
	Hash   int
	Tracks int
	Frame  int
	Model  string
	Owner  string
}

type kkRollbackAdded struct {
	Bound  bool
	Guide  int
	Hash   int
	Tracks int
	Frame  int
	Keys   []kkRollbackKey
}

type kkRollbackSample struct {
	Stage    string
	Mode     string
	Clock    float64
	Duration float64
	Playing  bool
	Selected bool
	Tracks   int
	Owned    int
	Right    int
	Frame    int
	Bone     [4]float64
	Input    [3]float64
	Primary  kkRollbackArm
	Observer kkRollbackArm
}

type kkRollbackArm struct {
	Actor    int
	Person   int
	Instance int
	Guide    int
	Hash     int
	Root     [3]float64
	Bone     string
	Bound    bool
	Same     bool
	Enabled  bool
	Keys     []kkRollbackKey
	Input    [3]float64
	Target   [4]float64
	Rotation [4]float64
}

type kkRollbackKey struct {
	T     float64
	Q     [4]float64
	Curve kkRollbackCurve
}

type kkRollbackCurve [2][4]float64

func (c *kkRollbackCurve) UnmarshalJSON(data []byte) error {
	var rows [][]json.RawMessage
	if err := json.Unmarshal(data, &rows); err != nil {
		return err
	}
	if len(rows) != 2 {
		return errors.New("曲线必须为 2×4")
	}
	for i, row := range rows {
		values, err := kkRollbackNumbers(row, 4)
		if err != nil {
			return fmt.Errorf("第 %d 行曲线: %w", i+1, err)
		}
		copy(c[i][:], values)
	}
	return nil
}

type kkRollbackLog struct {
	Build         kkRollbackBuild
	Start         kkRollbackStart
	Preset        kkRollbackPreset
	Scene         kkRollbackState
	Clear         kkRollbackState
	Cleanup       kkRollbackState
	Cards         []kkRollbackCard
	Requests      []kkRollbackRequest
	Registered    []kkRollbackRegistered
	Additions     []kkRollbackAdded
	Samples       []kkRollbackSample
	Envelopes     []kkRollbackEnvelope
	RolledBack    int
	PausedSamples int
}

var kkRollbackRequired = map[string][]string{
	"build":            {"event", "study", "profile", "experiment", "task", "assembly", "pid"},
	"start":            {"event", "session", "task", "assembly", "pid", "frame"},
	"complete":         {"event", "session", "frame"},
	"scene":            {"event", "session", "frame", "clock", "duration", "objects", "tracks", "playing"},
	"preset":           {"event", "session", "frame", "name", "key"},
	"wrist_clear":      {"event", "session", "frame", "objects", "tracks"},
	"cleanup":          {"event", "session", "frame", "empty", "selected", "objects", "tracks", "clock", "duration", "playing"},
	"persistence_card": {"event", "session", "frame", "stage", "name", "bytes", "sha256"},
	"register_request": {"event", "session", "frame", "selected", "guide"},
	"registered":       {"event", "session", "frame", "actor", "guide", "hash", "tracks", "model", "owner"},
	"batch_added":      {"event", "session", "frame", "bound", "guide", "hash", "tracks", "keys"},
	"duo_sample":       {"event", "session", "frame", "stage", "mode", "clock", "duration", "playing", "selected", "tracks", "owned", "right", "bone", "input", "primary", "observer"},
}

var kkRollbackArmRequired = []string{
	"actor", "person", "instance", "guide", "hash", "root", "bone", "bound", "same", "enabled",
	"keys", "input", "target", "rotation",
}

func kkRollbackRead(r io.Reader) (*kkRollbackLog, error) {
	if r == nil {
		return nil, errors.New("回执读取器为空")
	}
	scanner := bufio.NewScanner(r)
	scanner.Buffer(make([]byte, 64*1024), 4*1024*1024)
	var rows [][]byte
	for scanner.Scan() {
		line := bytes.TrimSpace(scanner.Bytes())
		if len(line) == 0 {
			return nil, fmt.Errorf("回执第 %d 行为空", len(rows)+1)
		}
		rows = append(rows, append([]byte(nil), line...))
	}
	if err := scanner.Err(); err != nil {
		return nil, fmt.Errorf("读取回执: %w", err)
	}
	if len(rows) < 3 {
		return nil, errors.New("回执不完整")
	}
	log := &kkRollbackLog{Envelopes: make([]kkRollbackEnvelope, len(rows))}
	for i, raw := range rows {
		object, err := kkRollbackObject(raw)
		if err != nil {
			return nil, fmt.Errorf("回执第 %d 行: %w", i+1, err)
		}
		eventRaw, ok := object["event"]
		if !ok {
			return nil, fmt.Errorf("回执第 %d 行缺少字段 event", i+1)
		}
		var event string
		if err := json.Unmarshal(eventRaw, &event); err != nil || event == "" {
			return nil, fmt.Errorf("回执第 %d 行 event 无效", i+1)
		}
		if err := kkRollbackShape(event, object); err != nil {
			return nil, fmt.Errorf("回执第 %d 行 %s: %w", i+1, event, err)
		}
		var env kkRollbackEnvelope
		if err := kkRollbackDecode(raw, &env); err != nil {
			return nil, fmt.Errorf("回执第 %d 行: %w", i+1, err)
		}
		log.Envelopes[i] = env
	}
	first, last := log.Envelopes[0], log.Envelopes[len(log.Envelopes)-1]
	if first.Event != "build" || log.Envelopes[1].Event != "start" || last.Event != "complete" {
		return nil, errors.New("回执缺少 build、start 或 complete")
	}
	if err := kkRollbackDecode(rows[0], &log.Build); err != nil {
		return nil, fmt.Errorf("build 事件: %w", err)
	}
	if err := kkRollbackDecode(rows[1], &log.Start); err != nil {
		return nil, fmt.Errorf("start 事件: %w", err)
	}
	if log.Start.Session == "" {
		return nil, errors.New("会话为空")
	}
	for i := 1; i < len(log.Envelopes); i++ {
		if log.Envelopes[i].Session != log.Start.Session {
			return nil, fmt.Errorf("第 %d 行会话不一致", i+1)
		}
		if i+1 < len(log.Envelopes) && log.Envelopes[i].Frame > log.Envelopes[i+1].Frame {
			return nil, fmt.Errorf("第 %d 行帧序倒退", i+2)
		}
	}
	var err error
	if log.Preset, err = kkRollbackOne[kkRollbackPreset](rows, log.Envelopes, "preset"); err != nil {
		return nil, err
	}
	if log.Scene, err = kkRollbackOne[kkRollbackState](rows, log.Envelopes, "scene"); err != nil {
		return nil, err
	}
	if log.Clear, err = kkRollbackOne[kkRollbackState](rows, log.Envelopes, "wrist_clear"); err != nil {
		return nil, err
	}
	if log.Cleanup, err = kkRollbackOne[kkRollbackState](rows, log.Envelopes, "cleanup"); err != nil {
		return nil, err
	}
	if log.Cards, err = kkRollbackCollect[kkRollbackCard](rows, log.Envelopes, "persistence_card"); err != nil {
		return nil, err
	}
	if log.Requests, err = kkRollbackCollect[kkRollbackRequest](rows, log.Envelopes, "register_request"); err != nil {
		return nil, err
	}
	if log.Registered, err = kkRollbackCollect[kkRollbackRegistered](rows, log.Envelopes, "registered"); err != nil {
		return nil, err
	}
	if log.Additions, err = kkRollbackCollect[kkRollbackAdded](rows, log.Envelopes, "batch_added"); err != nil {
		return nil, err
	}
	if log.Samples, err = kkRollbackCollect[kkRollbackSample](rows, log.Envelopes, "duo_sample"); err != nil {
		return nil, err
	}
	return log, nil
}

func kkRollbackDecode(raw []byte, dst any) error {
	if err := json.Unmarshal(raw, dst); err != nil {
		return fmt.Errorf("字段无效: %w", err)
	}
	return nil
}

func kkRollbackCollect[T any](rows [][]byte, envs []kkRollbackEnvelope, event string) ([]T, error) {
	var out []T
	for i, env := range envs {
		if env.Event != event {
			continue
		}
		var item T
		if err := kkRollbackDecode(rows[i], &item); err != nil {
			return nil, fmt.Errorf("第 %d 行 %s: %w", i+1, event, err)
		}
		out = append(out, item)
	}
	return out, nil
}

func kkRollbackOne[T any](rows [][]byte, envs []kkRollbackEnvelope, event string) (T, error) {
	var zero T
	items, err := kkRollbackCollect[T](rows, envs, event)
	if err != nil {
		return zero, err
	}
	if len(items) != 1 {
		return zero, fmt.Errorf("%s 事件数量为 %d，应为 1", event, len(items))
	}
	return items[0], nil
}

func kkRollbackShape(event string, object map[string]json.RawMessage) error {
	allowed := map[string]bool{"event": true, "session": true, "frame": true, "stage": true, "mode": true}
	fields, known := kkRollbackRequired[event]
	for _, field := range fields {
		allowed[field] = true
	}
	if err := kkRollbackCase(object, allowed); err != nil {
		return err
	}
	if _, ok := object["event"]; !ok {
		return errors.New("缺少字段 event")
	}
	if event != "build" {
		for _, name := range []string{"session", "frame"} {
			if _, ok := object[name]; !ok {
				return fmt.Errorf("缺少字段 %s", name)
			}
		}
	}
	if known {
		for _, name := range fields {
			value, ok := object[name]
			if !ok {
				return fmt.Errorf("缺少字段 %s", name)
			}
			if bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
				return fmt.Errorf("字段 %s 为空", name)
			}
		}
	}
	if event == "duo_sample" {
		for _, item := range []struct {
			name   string
			length int
		}{{"input", 3}, {"bone", 4}} {
			if err := kkRollbackArray(object[item.name], item.length); err != nil {
				return fmt.Errorf("%s: %w", item.name, err)
			}
		}
		for _, name := range []string{"primary", "observer"} {
			if err := kkRollbackArmShape(object[name], name); err != nil {
				return err
			}
		}
	}
	if event == "batch_added" {
		return kkRollbackKeysShape(object["keys"])
	}
	return nil
}

func kkRollbackObject(raw []byte) (map[string]json.RawMessage, error) {
	decoder := json.NewDecoder(bytes.NewReader(raw))
	token, err := decoder.Token()
	if err != nil {
		return nil, err
	}
	delim, ok := token.(json.Delim)
	if !ok || delim != '{' {
		return nil, errors.New("应为 JSON 对象")
	}
	object := make(map[string]json.RawMessage)
	for decoder.More() {
		token, err := decoder.Token()
		if err != nil {
			return nil, err
		}
		key, ok := token.(string)
		if !ok {
			return nil, errors.New("对象键无效")
		}
		if _, exists := object[key]; exists {
			return nil, fmt.Errorf("字段 %s 重复", key)
		}
		var value json.RawMessage
		if err := decoder.Decode(&value); err != nil {
			return nil, err
		}
		object[key] = value
	}
	if _, err := decoder.Token(); err != nil {
		return nil, err
	}
	var extra any
	if err := decoder.Decode(&extra); err != io.EOF {
		if err == nil {
			return nil, errors.New("对象后有多余数据")
		}
		return nil, err
	}
	return object, nil
}

func kkRollbackCase(object map[string]json.RawMessage, allowed map[string]bool) error {
	for key := range object {
		for field := range allowed {
			if key != field && strings.EqualFold(key, field) {
				return fmt.Errorf("字段 %s 大小写或折叠异常", key)
			}
		}
	}
	return nil
}

func kkRollbackArray(raw json.RawMessage, length int) error {
	var items []json.RawMessage
	if err := json.Unmarshal(raw, &items); err != nil {
		return fmt.Errorf("不是数组: %w", err)
	}
	_, err := kkRollbackNumbers(items, length)
	return err
}

func kkRollbackNumbers(items []json.RawMessage, length int) ([]float64, error) {
	if len(items) != length {
		return nil, fmt.Errorf("元素数量为 %d，应为 %d", len(items), length)
	}
	values := make([]float64, length)
	for i, item := range items {
		if bytes.Equal(bytes.TrimSpace(item), []byte("null")) {
			return nil, fmt.Errorf("第 %d 个元素为空", i+1)
		}
		if err := json.Unmarshal(item, &values[i]); err != nil {
			return nil, fmt.Errorf("第 %d 个元素不是数字", i+1)
		}
	}
	return values, nil
}

func kkRollbackArmShape(raw json.RawMessage, name string) error {
	object, err := kkRollbackObject(raw)
	if err != nil {
		return fmt.Errorf("%s 无效: %w", name, err)
	}
	allowed := make(map[string]bool, len(kkRollbackArmRequired))
	for _, field := range kkRollbackArmRequired {
		allowed[field] = true
	}
	if err := kkRollbackCase(object, allowed); err != nil {
		return fmt.Errorf("%s: %w", name, err)
	}
	for _, field := range kkRollbackArmRequired {
		value, ok := object[field]
		if !ok {
			return fmt.Errorf("%s 缺少字段 %s", name, field)
		}
		if field == "keys" {
			if bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
				continue
			}
			if err := kkRollbackKeysShape(value); err != nil {
				return fmt.Errorf("%s: %w", name, err)
			}
			continue
		}
		if bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
			return fmt.Errorf("%s 字段 %s 为空", name, field)
		}
	}
	for _, item := range []struct {
		name   string
		length int
	}{{"root", 3}, {"input", 3}, {"target", 4}, {"rotation", 4}} {
		if err := kkRollbackArray(object[item.name], item.length); err != nil {
			return fmt.Errorf("%s %s: %w", name, item.name, err)
		}
	}
	return nil
}

func kkRollbackKeysShape(raw json.RawMessage) error {
	var items []json.RawMessage
	if err := json.Unmarshal(raw, &items); err != nil {
		return fmt.Errorf("keys 无效: %w", err)
	}
	allowed := map[string]bool{"t": true, "q": true, "curve": true}
	for i, item := range items {
		key, err := kkRollbackObject(item)
		if err != nil {
			return fmt.Errorf("第 %d 个键: %w", i+1, err)
		}
		if err := kkRollbackCase(key, allowed); err != nil {
			return fmt.Errorf("第 %d 个键: %w", i+1, err)
		}
		for _, field := range []string{"t", "q", "curve"} {
			value, ok := key[field]
			if !ok || bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
				return fmt.Errorf("第 %d 个键缺少 %s", i+1, field)
			}
		}
		if err := kkRollbackArray(key["q"], 4); err != nil {
			return fmt.Errorf("第 %d 个键 q: %w", i+1, err)
		}
	}
	return nil
}

func kkRollbackCheck(log *kkRollbackLog, cardSHA256 string) error {
	expectedPreset := map[string]string{
		"duo-play": "ill_Default_Female",
		"duo-male": "ill_Default_Male",
	}[log.Build.Study]
	if expectedPreset == "" || log.Preset.Name != expectedPreset ||
		log.Build.Experiment != "腕轨冲突" || log.Build.Task != "body" ||
		log.Build.Assembly == "" || log.Build.Assembly != log.Start.Assembly ||
		log.Build.PID != log.Start.PID || log.Start.Task != "body" {
		return errors.New("双人物预设、程序集或任务异常")
	}
	if log.Scene.Clock != 0 || log.Scene.Tracks != 0 || log.Scene.Objects != 0 || log.Scene.Playing ||
		log.Clear.Objects != 0 || log.Clear.Tracks != 0 {
		return errors.New("双人物初始场景或清场异常")
	}
	if !log.Cleanup.Empty || log.Cleanup.Selected != 0 || log.Cleanup.Objects != 0 ||
		log.Cleanup.Tracks != 0 || log.Cleanup.Clock != 0 || log.Cleanup.Playing ||
		log.Scene.Clock != log.Cleanup.Clock || log.Scene.Tracks != log.Cleanup.Tracks ||
		log.Scene.Duration != log.Cleanup.Duration || log.Scene.Objects != log.Cleanup.Objects ||
		log.Scene.Playing != log.Cleanup.Playing {
		return errors.New("工作室清理失败")
	}
	if len(log.Cards) != 2 || log.Cards[0].Stage != "saved" || log.Cards[1].Stage != "loaded" {
		return errors.New("缺少保存或重载回执")
	}
	saved, loaded := log.Cards[0], log.Cards[1]
	if saved.Name != "已有腕轨.png" || saved.Name != loaded.Name || saved.Bytes != loaded.Bytes ||
		saved.SHA256 != loaded.SHA256 || saved.Bytes <= 8 || !kkRollbackHash(saved.SHA256) ||
		saved.SHA256 != cardSHA256 || saved.Frame >= log.Clear.Frame || log.Clear.Frame >= loaded.Frame {
		return errors.New("卡片保存、重载或 SHA-256 不符")
	}
	if len(log.Requests) != 8 || len(log.Registered) != 8 || len(log.Additions) != 6 || len(log.Samples) == 0 {
		return errors.New("双人物注册或轨道数异常")
	}
	if log.Cleanup.Frame < log.Samples[len(log.Samples)-1].Frame {
		return errors.New("清场发生在回退采样之前")
	}
	actual := kkRollbackActualOrder(log.Envelopes)
	expected := kkRollbackExpectedOrder()
	if !slices.Equal(actual, expected) {
		return errors.New("回退事件顺序异常")
	}
	first := log.Samples[0]
	if first.Primary.Actor != log.Preset.Key {
		return errors.New("主角绑定异常")
	}
	targets := make([]kkRollbackArm, 0, 8)
	targets = append(targets, first.Observer, first.Primary)
	old := first
	for _, added := range log.Additions {
		targets = append(targets, kkRollbackArm{Guide: added.Guide, Hash: added.Hash})
	}
	for i, request := range log.Requests {
		reg := log.Registered[i]
		target := targets[i]
		want := i + 1
		if want > 3 {
			want = 3
		}
		if !request.Selected || request.Guide != reg.Guide || request.Guide != target.Guide ||
			reg.Owner != "Timeline" || reg.Model != "guideObjectRot" ||
			request.Frame != reg.Frame || reg.Hash != target.Hash || reg.Tracks != want ||
			(i < 2 && reg.Actor != target.Actor) {
			return fmt.Errorf("第 %d 次轨道注册身份或时间不符", i+1)
		}
	}
	groups, err := kkRollbackGroups(log.Samples)
	if err != nil {
		return err
	}
	rolledBack, pausedSamples := 0, 0
	for i, mode := range []string{"original", "reloaded"} {
		group := groups[i]
		base := group[0]
		primary, observer := base.Primary, base.Observer
		if base.Stage != "paused" || !kkRollbackDistinct(primary, observer) ||
			base.Right == primary.Guide || base.Right == observer.Guide {
			return fmt.Errorf("%s 段同名腕轨重复绑定", mode)
		}
		if i == 0 {
			if group[len(group)-1].Stage != "stopped" || group[len(group)-1].Frame != saved.Frame {
				return errors.New("存卡时刻或停止采样异常")
			}
		} else {
			if base.Frame != loaded.Frame+10 || !kkRollbackFresh(primary, observer, old.Primary, old.Observer) {
				return errors.New("重载后未重新绑定人物实例")
			}
		}
		for j := 0; j < 3; j++ {
			added, reg := log.Additions[i*3+j], log.Registered[i*3+j+2]
			if added.Guide != base.Right || !added.Bound || added.Tracks != 3 ||
				reg.Actor != primary.Actor || added.Frame != base.Frame+j || reg.Frame != added.Frame ||
				added.Hash == primary.Hash || added.Hash == observer.Hash {
				return fmt.Errorf("%s 第 %d 次新增腕轨误绑", mode, j+1)
			}
			if err := kkRollbackKeys(added.Keys, 0); err != nil {
				return fmt.Errorf("%s 新增腕轨: %w", mode, err)
			}
		}
		if len(group) < 32 {
			return fmt.Errorf("%s 样本数不足", mode)
		}
		paused := group[:15]
		if group[15].Stage != "zero" || group[len(group)-1].Stage != "stopped" ||
			group[15].Frame != base.Frame+7 {
			return fmt.Errorf("%s 暂停、归零或停止采样缺失", mode)
		}
		rolled := 0
		for _, sample := range group {
			if sample.Stage == "rollback" {
				rolled++
			}
		}
		if rolled != 2 {
			return fmt.Errorf("%s 回退次数为 %d", mode, rolled)
		}
		rolledBack += rolled
		for j, sample := range paused {
			during := j == 3 || j == 4 || j == 9 || j == 10
			wantTracks := 2
			if during {
				wantTracks = 3
			}
			wantFrame := base.Frame
			if j >= 6 {
				wantFrame++
			}
			if j >= 12 {
				wantFrame++
			}
			if sample.Clock != 0.25 || sample.Playing || sample.Selected == during ||
				sample.Tracks != wantTracks || sample.Owned != wantTracks ||
				sample.Primary.Enabled != !(j >= 7 && j <= 11) || sample.Frame != wantFrame {
				return fmt.Errorf("%s 第 %d 个暂停样本状态异常", mode, j+1)
			}
		}
		pausedSamples += len(paused)
		frames := group[16 : len(group)-1]
		if len(frames) < 2 || frames[0].Clock <= 0 || frames[len(frames)-2].Clock >= 1 ||
			frames[len(frames)-1].Clock < 1 {
			return fmt.Errorf("%s 回放覆盖不足", mode)
		}
		previous := 0.0
		for i, sample := range frames {
			if sample.Stage != "play" || !sample.Playing || sample.Frame != group[15].Frame+1+i ||
				sample.Clock <= previous || sample.Clock-previous >= 0.1 {
				return fmt.Errorf("%s 第 %d 帧回放中断", mode, i+1)
			}
			previous = sample.Clock
		}
		if len(frames) != group[len(group)-1].Frame-group[15].Frame-10 {
			return fmt.Errorf("%s 回放帧数未对齐", mode)
		}
		zero, stopped := group[15], group[len(group)-1]
		if zero.Clock != 0 || zero.Playing || zero.Owned != zero.Tracks || zero.Tracks != 2 ||
			stopped.Clock != 0 || stopped.Playing || stopped.Owned != stopped.Tracks || stopped.Tracks != 2 {
			return fmt.Errorf("%s 重试后未复原双轨", mode)
		}
		for _, sample := range group[15:] {
			if !sample.Primary.Enabled {
				return fmt.Errorf("%s 重试后主轨未启用", mode)
			}
		}
		for _, sample := range group {
			if sample.Right != base.Right || sample.Duration != log.Scene.Duration ||
				kkRollbackDistance(sample.Input, [3]float64{}) >= 0.001 {
				return fmt.Errorf("%s 右腕残留或时长改变", mode)
			}
			if err := kkRollbackBoneReset(sample.Bone); err != nil {
				return fmt.Errorf("%s: %w", mode, err)
			}
		}
		for _, role := range []struct {
			name    string
			peak    float64
			primary bool
		}{{"primary", 8, true}, {"observer", -6, false}} {
			peak := role.peak
			arm := make([]kkRollbackArm, 0, len(group))
			if role.primary {
				for _, sample := range group {
					arm = append(arm, sample.Primary)
				}
			} else {
				for _, sample := range group {
					arm = append(arm, sample.Observer)
				}
			}
			if err := kkRollbackKeys(arm[0].Keys, peak); err != nil {
				return fmt.Errorf("%s %s 原轨键: %w", mode, role.name, err)
			}
			firstKeys := first.Primary.Keys
			if !role.primary {
				firstKeys = first.Observer.Keys
			}
			for j, sample := range group {
				w := arm[j]
				if !w.Bound || !w.Same || w.Bone != "cf_j_hand_L" ||
					(!role.primary && !w.Enabled) || !kkRollbackSameArm(w, arm[0]) ||
					!kkRollbackKeysMatch(w.Keys, firstKeys, sample.Playing) {
					return fmt.Errorf("%s %s 人物身份或原轨键异常", mode, role.name)
				}
				wantRoot := 0.0
				if !role.primary {
					wantRoot = 1.25
				}
				if kkRollbackDistance(w.Root, [3]float64{wantRoot, 0, 0}) >= 0.001 {
					return fmt.Errorf("%s %s 根位置异常", mode, role.name)
				}
				u := math.Max(0, 1-math.Abs(2*sample.Clock-1))
				angle := peak * u * u * (3 - 2*u)
				q := kkRollbackZ(angle)
				guess := kkRollbackGuide(w.Input)
				for _, actual := range [][4]float64{guess, w.Target, w.Rotation} {
					delta, err := kkRollbackAngle(q, actual)
					if err != nil || delta >= 0.01 {
						return fmt.Errorf("%s %s 第 %d 帧腕轨角差 %.6g°", mode, role.name, j+1, delta)
					}
				}
			}
		}
	}
	if rolledBack != 4 || pausedSamples != 30 {
		return errors.New("回退或暂停样本计数异常")
	}
	log.RolledBack, log.PausedSamples = rolledBack, pausedSamples
	return nil
}

func kkRollbackGroups(samples []kkRollbackSample) ([2][]kkRollbackSample, error) {
	var groups [2][]kkRollbackSample
	reloaded := false
	for _, sample := range samples {
		switch sample.Mode {
		case "original":
			if reloaded {
				return groups, errors.New("两段采样顺序异常")
			}
			groups[0] = append(groups[0], sample)
		case "reloaded":
			reloaded = true
			groups[1] = append(groups[1], sample)
		default:
			return groups, errors.New("采样模式无效")
		}
	}
	if len(groups[0]) == 0 || len(groups[1]) == 0 {
		return groups, errors.New("缺少存卡前或重载后采样")
	}
	return groups, nil
}

func kkRollbackActualOrder(envs []kkRollbackEnvelope) []string {
	tracked := map[string]bool{"register_request": true, "registered": true, "batch_added": true,
		"persistence_card": true, "wrist_clear": true}
	var out []string
	for _, env := range envs {
		switch {
		case env.Event == "duo_sample":
			if env.Stage != "play" {
				out = append(out, env.Stage)
			}
		case tracked[env.Event]:
			out = append(out, env.Event)
		}
	}
	return out
}

func kkRollbackExpectedOrder() []string {
	setup := []string{"register_request", "registered"}
	appendBatch := []string{"request", setup[0], setup[1], "batch_added"}
	attempt := append([]string{"before"}, appendBatch...)
	attempt = append(attempt, "request", "removing", "rollback", "next")
	cycle := []string{"paused"}
	cycle = append(cycle, attempt...)
	cycle = append(cycle, attempt...)
	cycle = append(cycle, appendBatch...)
	cycle = append(cycle, "retried", "zero", "stopped")
	var out []string
	out = append(out, setup...)
	out = append(out, setup...)
	out = append(out, cycle...)
	out = append(out, "persistence_card", "wrist_clear", "persistence_card")
	out = append(out, cycle...)
	return out
}

func kkRollbackDistinct(a, b kkRollbackArm) bool {
	return a.Actor != b.Actor && a.Person != b.Person && a.Instance != b.Instance &&
		a.Guide != b.Guide && a.Hash != b.Hash
}

func kkRollbackFresh(p, o, oldP, oldO kkRollbackArm) bool {
	return p.Person != oldP.Person && p.Person != oldO.Person && o.Person != oldP.Person &&
		o.Person != oldO.Person && p.Instance != oldP.Instance && p.Instance != oldO.Instance &&
		o.Instance != oldP.Instance && o.Instance != oldO.Instance
}

func kkRollbackSameArm(a, b kkRollbackArm) bool {
	return a.Actor == b.Actor && a.Person == b.Person && a.Instance == b.Instance &&
		a.Guide == b.Guide && a.Hash == b.Hash
}

func kkRollbackKeysMatch(keys, first []kkRollbackKey, playing bool) bool {
	if playing {
		return keys == nil
	}
	return keys != nil && slices.Equal(keys, first)
}

func kkRollbackKeys(keys []kkRollbackKey, middle float64) error {
	times := [3]float64{0, 0.5, 1}
	angles := [3]float64{0, middle, 0}
	if len(keys) != 3 {
		return errors.New("键数量异常")
	}
	curve := kkRollbackCurve{{0, 0, 0, 0}, {1, 1, 0, 0}}
	for i, key := range keys {
		if key.T != times[i] || key.Curve != curve {
			return errors.New("键时刻或切线异常")
		}
		q := key.Q
		norm := q[0]*q[0] + q[1]*q[1] + q[2]*q[2] + q[3]*q[3]
		if math.Abs(norm-1) >= 1e-6 {
			return errors.New("键旋转未归一化")
		}
		delta, err := kkRollbackAngle(q, kkRollbackZ(angles[i]))
		if err != nil || delta >= 0.001 {
			return errors.New("腕轨角度异常")
		}
	}
	return nil
}

func kkRollbackBoneReset(bone [4]float64) error {
	delta, err := kkRollbackAngle(bone, [4]float64{0, 0, 0, 1})
	if err != nil || delta >= 0.01 {
		return errors.New("腕骨角度异常")
	}
	return nil
}

func kkRollbackDistance(a, b [3]float64) float64 {
	var sum float64
	for i := range a {
		d := a[i] - b[i]
		sum += d * d
	}
	return math.Sqrt(sum)
}

func kkRollbackGuide(input [3]float64) [4]float64 {
	qz := kkRollbackAxis(2, input[2])
	qx := kkRollbackAxis(0, input[0])
	qy := kkRollbackAxis(1, input[1])
	return kkRollbackMul(kkRollbackMul(qy, qx), qz)
}

func kkRollbackAxis(axis int, degrees float64) [4]float64 {
	half := degrees * math.Pi / 360
	var q [4]float64
	q[axis] = math.Sin(half)
	q[3] = math.Cos(half)
	return q
}

func kkRollbackZ(degrees float64) [4]float64 {
	return kkRollbackAxis(2, degrees)
}

func kkRollbackMul(a, b [4]float64) [4]float64 {
	return [4]float64{
		a[3]*b[0] + a[0]*b[3] + a[1]*b[2] - a[2]*b[1],
		a[3]*b[1] - a[0]*b[2] + a[1]*b[3] + a[2]*b[0],
		a[3]*b[2] + a[0]*b[1] - a[1]*b[0] + a[2]*b[3],
		a[3]*b[3] - a[0]*b[0] - a[1]*b[1] - a[2]*b[2],
	}
}

func kkRollbackAngle(a, b [4]float64) (float64, error) {
	an, bn := 0.0, 0.0
	for i := range a {
		an += a[i] * a[i]
		bn += b[i] * b[i]
	}
	if an == 0 || bn == 0 || math.IsNaN(an) || math.IsNaN(bn) || math.IsInf(an, 0) || math.IsInf(bn, 0) {
		return 0, errors.New("旋转无效")
	}
	dot := 0.0
	for i := range a {
		dot += a[i] * b[i]
	}
	dot = math.Abs(dot / math.Sqrt(an*bn))
	if dot > 1 {
		dot = 1
	}
	return 2 * math.Acos(dot) * 180 / math.Pi, nil
}

func kkRollbackHash(hash string) bool {
	if len(hash) != 64 {
		return false
	}
	for i := 0; i < len(hash); i++ {
		ch := hash[i]
		if !(ch >= '0' && ch <= '9' || ch >= 'a' && ch <= 'f') {
			return false
		}
	}
	return true
}
