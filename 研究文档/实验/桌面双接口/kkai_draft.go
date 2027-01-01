package desktop

import (
	"bytes"
	"context"
	"crypto/sha256"
	"errors"
	"fmt"
	"math"
	"regexp"
	"slices"
	"strconv"
)

type kkEdit struct {
	Track  int       `json:"track"`
	Key    int       `json:"key"`
	Values []float64 `json:"values"`
}

type kkProposal struct {
	Changes []kkEdit `json:"changes"`
}

type kkChange struct {
	Track       kkTrack  `json:"target"`
	Key         int      `json:"key"`
	Time        string   `json:"time"`
	Before      []string `json:"before"`
	After       []string `json:"after"`
	start, end  int64
	replacement []byte
}

type kkDraft struct {
	Source   string     `json:"timelineSHA256"`
	Output   string     `json:"draftSHA256"`
	Changes  []kkChange `json:"changes"`
	Request  kkProposal `json:"request"`
	Motion   *kkShot    `json:"motion,omitempty"`
	xml      []byte
	expected map[kkTrackID][]kkKey
}

var kkAttribute = regexp.MustCompile(`([^\s=]+)\s*=\s*("[^"]*"|'[^']*')`)

// Replace just the numeric/boolean attribute values on a verified key tag.
// Keep time, curve tangents, plugin-specific children and original order byte exact.
func kkReplace(tag []byte, change kkChange) ([]byte, error) {
	var out bytes.Buffer
	from, count := 0, 0
	for _, loc := range kkAttribute.FindAllSubmatchIndex(tag, -1) {
		name := string(tag[loc[2]:loc[3]])
		i := slices.Index(change.Track.Channels, name)
		if i < 0 {
			continue
		}
		start, end := loc[4]+1, loc[5]-1
		if string(tag[start:end]) != change.Before[i] {
			return nil, errors.New("键值原文不一致")
		}
		out.Write(tag[from:start])
		out.WriteString(change.After[i])
		from = end
		count++
	}
	if count != len(change.Before) {
		return nil, errors.New("无法定位全部键值")
	}
	out.Write(tag[from:])
	return out.Bytes(), nil
}

func (s *kkScene) prepare(ctx context.Context, edit kkEdit) (kkChange, error) {
	var change kkChange
	t, err := s.track(edit.Track)
	if err != nil {
		return change, err
	}
	if t.Reason != "" {
		return change, errors.New(t.Reason)
	}
	if err := s.checkRotationTrack(t); err != nil {
		return change, err
	}
	if edit.Key < 0 || edit.Key >= t.Keys || len(edit.Values) != len(t.Channels) || len(t.Channels) == 0 {
		return change, errors.New("键号或通道数量错误")
	}
	keys, err := s.keys(ctx, t, edit.Key, 1)
	if err != nil {
		return change, err
	}
	if len(keys) != 1 {
		return change, errors.New("未找到原始键")
	}
	k := keys[0]
	change = kkChange{Track: t, Key: k.Index, Time: k.Fields["time"], start: k.start, end: k.end}
	when, err := strconv.ParseFloat(change.Time, 32)
	if err != nil || math.IsNaN(when) || math.IsInf(when, 0) {
		return change, errors.New("键时间无效")
	}
	norm := 0.0
	for i, ch := range t.Channels {
		before, ok := k.Fields[ch]
		if !ok {
			return change, errors.New("原始键缺少通道 " + ch)
		}
		v := float64(float32(edit.Values[i]))
		if math.IsNaN(v) || math.IsInf(v, 0) {
			return change, errors.New("键值超出 Single 范围")
		}
		after := strconv.FormatFloat(v, 'g', -1, 32)
		switch t.Model {
		case "lightOnOff", "targetEnabled":
			if edit.Values[i] != 0 && edit.Values[i] != 1 {
				return change, errors.New("开关只接受 0 或 1")
			}
			if before != "true" && before != "false" && before != "1" && before != "0" {
				return change, errors.New("原始开关无效")
			}
			after = strconv.FormatBool(v == 1)
		default:
			orig, err := strconv.ParseFloat(before, 32)
			if err != nil || math.IsNaN(orig) || math.IsInf(orig, 0) {
				return change, errors.New("原始通道值无效")
			}
			if orig == v {
				after = before
			}
		}
		norm += v * v
		change.Before = append(change.Before, before)
		change.After = append(change.After, after)
	}
	if slices.Equal(t.Channels, kkQuaternion) && math.Abs(norm-1) > 0.0001 {
		return change, errors.New("旋转须提供归一化 xyzw 四元数")
	}
	if t.Model == "cameraFOV" && (float32(edit.Values[0]) <= 0 || float32(edit.Values[0]) >= 180) {
		return change, errors.New("透视视角须在 0 到 180 度之间")
	}
	change.replacement, err = kkReplace(s.raw[k.start:k.end], change)
	return change, err
}

func (s *kkScene) draft(ctx context.Context, in kkProposal) (kkDraft, []byte, error) {
	var draft kkDraft
	if len(in.Changes) < 1 || len(in.Changes) > 64 {
		return draft, nil, errors.New("每次草稿接受 1 至 64 个键")
	}
	seen := map[[2]int]bool{}
	changes := make([]kkChange, 0, len(in.Changes))
	for _, edit := range in.Changes {
		id := [2]int{edit.Track, edit.Key}
		if seen[id] {
			return draft, nil, errors.New("一个原始键只能改一次")
		}
		seen[id] = true
		change, err := s.prepare(ctx, edit)
		if err != nil {
			return draft, nil, fmt.Errorf("轨 %d，键 %d：%w", edit.Track, edit.Key, err)
		}
		changes = append(changes, change)
	}
	slices.SortFunc(changes, func(a, b kkChange) int { return int(a.start - b.start) })
	var buf bytes.Buffer
	var start int64
	for _, change := range changes {
		buf.Write(s.raw[start:change.start])
		buf.Write(change.replacement)
		start = change.end
	}
	buf.Write(s.raw[start:])
	if buf.Len() > shareTimelineMax {
		return draft, nil, errors.New("草稿超出 Timeline XML 大小限制")
	}
	if bytes.Equal(s.raw, buf.Bytes()) {
		return draft, nil, errors.New("没有数值变化")
	}
	tl := defaultSceneTimeline(0)
	if err := tl.readXML(ctx, buf.Bytes(), sceneTimelineClues{}); err != nil {
		return draft, nil, err
	}
	if tl.Keyframes != s.info.Timeline.Keyframes || tl.Tracks != len(s.tracks) {
		return draft, nil, errors.New("草稿复读失败")
	}
	if err := s.current(); err != nil {
		return draft, nil, err
	}
	draft = kkDraft{Source: s.hash, Output: fmt.Sprintf("%x", sha256.Sum256(buf.Bytes())), Changes: changes, Request: in}
	return draft, buf.Bytes(), nil
}

type kkPlacement struct {
	TreeIndex int       `json:"treeIndex"`
	Operation string    `json:"operation"`
	Position  []float64 `json:"position"`
	Rotation  []float64 `json:"rotation"`
	Scale     []float64 `json:"scale"`
}

type kkLayout struct {
	Placements []kkPlacement `json:"placements"`
}

func (s *kkScene) layout(in kkLayout) (kkObject, error) {
	if len(in.Placements) < 1 || len(in.Placements) > 64 {
		return nil, errors.New("布局草稿接受 1 至 64 项")
	}
	if !s.info.Environment.Complete {
		return nil, errors.New("需要完整的场景对象树")
	}
	rows := []kkObject{}
	moved := map[int]bool{}
	for _, p := range in.Placements {
		i := p.TreeIndex
		if i < 0 || i >= len(s.info.Objects) || s.info.Objects[i].ObjectType != 1 {
			return nil, errors.New("需要场景中已存在的道具作为来源")
		}
		switch p.Operation {
		case "move":
			if moved[i] {
				return nil, errors.New("同一道具重复移动")
			}
			moved[i] = true
		case "copy":
		default:
			return nil, errors.New("布局操作须为 move 或 copy")
		}
		for _, xyz := range [][]float64{p.Position, p.Rotation, p.Scale} {
			if len(xyz) != 3 {
				return nil, errors.New("请按原卡字段提供三维坐标")
			}
			for _, v := range xyz {
				if math.IsNaN(v) || math.Abs(v) > math.MaxFloat32 {
					return nil, errors.New("坐标超出 Single 范围")
				}
			}
		}
		rows = append(rows, kkObject{"source": s.object(i), "proposal": p})
	}
	return kkObject{"mode": "layout_plan_only", "space": "saved_transform_under_same_parent", "placements": rows}, nil
}
