package desktop

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"encoding/xml"
	"errors"
	"fmt"
	"io"
	"strings"
)

type kkObject = map[string]any

type kkControl struct {
	Path     string
	Mask     int
	Rotation bool `json:"rotation_enabled"`
}

type kkCalibration struct {
	FK, IK []kkControl
	Parts  []int
}

type kkScene struct {
	info        *sceneAnalysis
	calibration kkCalibration
	raw         []byte
	tracks      []kkTrack
	hash        string
	conflicts   []int
}

type kkTrack struct {
	Index      int               `json:"track"`
	Owner      string            `json:"owner"`
	Model      string            `json:"model"`
	Target     *int              `json:"treeIndex"`
	Parameters map[string]string `json:"parameters"`
	Enabled    bool              `json:"enabled"`
	Keys       int               `json:"keys"`
	Domain     string            `json:"domain"`
	Channels   []string          `json:"channels,omitempty"`
	Reason     string            `json:"blocked,omitempty"`
	start, end int64
}

func (s *kkScene) current() error {
	f, err := s.info.input.open()
	if err != nil {
		return errors.New("源卡不可用，请重新分析")
	}
	defer f.Close()
	return checkSceneInput(s.info.input, f)
}

func newKKScene(ctx context.Context, info *sceneAnalysis) (*kkScene, error) {
	if !info.IsScene {
		return nil, errors.New("需要可识别的 KK 或 KKS 场景卡")
	}
	s := &kkScene{info: info}
	if err := json.Unmarshal([]byte(kkaiPaths), &s.calibration); err != nil {
		return nil, err
	}
	tl := info.Timeline
	if tl.ParseError != "" || tl.Tracks != len(tl.previewTracks) {
		return nil, errors.New("Timeline 解析不完整")
	}
	if tl.Tracks == 0 {
		return s, s.current()
	}
	f, err := info.input.open()
	if err != nil {
		return nil, err
	}
	defer f.Close()
	if err = checkSceneInput(info.input, f); err != nil {
		return nil, err
	}
	s.raw = make([]byte, tl.xmlSize)
	if _, err = f.ReadAt(s.raw, info.PNGSize+tl.xmlOffset); err != nil {
		return nil, err
	}
	if sha256.Sum256(s.raw) != tl.xmlHash {
		return nil, errors.New("Timeline 内容已变化")
	}
	s.hash = fmt.Sprintf("%x", tl.xmlHash)
	// Retain exact track spans. The display preview truncates times after 256 keys.
	d := xml.NewDecoder(bytes.NewReader(s.raw))
	for {
		if err = ctx.Err(); err != nil {
			return nil, err
		}
		start := d.InputOffset()
		token, err := d.Token()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, err
		}
		element, ok := token.(xml.StartElement)
		if !ok || element.Name.Local != "interpolable" {
			continue
		}
		if err = d.Skip(); err != nil {
			return nil, err
		}
		i := len(s.tracks)
		if i >= len(tl.previewTracks) {
			return nil, errors.New("多余的 Timeline 轨道")
		}
		row := tl.previewTracks[i]
		params, err := kkAttributes(element)
		if err != nil {
			return nil, err
		}
		t := kkTrack{Index: i, Owner: params["owner"], Model: params["id"], Target: row.Target,
			Enabled: !row.Disabled, Keys: row.Keyframes, Parameters: params, start: start, end: d.InputOffset()}
		if t.Model != row.ID {
			return nil, errors.New("轨道顺序不匹配")
		}
		enabled := params["enabled"]
		for _, key := range []string{"owner", "id", "enabled", "alias", "bgColorR", "bgColorG", "bgColorB"} {
			delete(params, key)
		}
		if s.bindingConflict(t) {
			s.conflicts = append(s.conflicts, i)
		}
		t.Domain, t.Channels, t.Reason = s.binding(t)
		if enabled != "true" && enabled != "1" && enabled != "false" && enabled != "0" {
			t.Enabled = false
			t.Reason = "轨道启用状态未知"
		} else if !t.Enabled {
			t.Reason = "轨道已禁用"
		}
		s.tracks = append(s.tracks, t)
	}
	if len(s.tracks) != tl.Tracks {
		return nil, errors.New("轨道数量不匹配")
	}
	// A stale rank anywhere can shift other tracks, including otherwise plausible
	// item-to-item matches. Global camera tracks have no objectIndex.
	if len(s.conflicts) > 0 {
		for i := range s.tracks {
			t := &s.tracks[i]
			if _, indexed := t.Parameters["objectIndex"]; indexed && t.Reason == "" {
				t.Reason = "此卡的 Timeline 对象索引存在类型冲突，需先核对绑定"
			}
		}
	}
	return s, checkSceneInput(info.input, f)
}

func (s *kkScene) bindingConflict(t kkTrack) bool {
	if _, indexed := t.Parameters["objectIndex"]; !indexed {
		return false
	}
	if t.Target == nil {
		return true
	}
	if t.Owner != "Timeline" {
		return false
	}
	kind := s.info.Objects[*t.Target].ObjectType
	switch {
	case strings.HasPrefix(t.Model, "light"):
		return kind != 2
	case strings.HasPrefix(t.Model, "item"):
		return kind != 1
	case strings.HasPrefix(t.Model, "char"):
		return kind != 0
	}
	return false
}

func kkAttributes(element xml.StartElement) (map[string]string, error) {
	attrs := make(map[string]string, len(element.Attr))
	for _, a := range element.Attr {
		name := a.Name.Local
		if a.Name.Space != "" {
			name = "{" + a.Name.Space + "}" + name
		}
		if _, ok := attrs[name]; ok {
			return nil, errors.New("XML 属性重复")
		}
		attrs[name] = a.Value
	}
	return attrs, nil
}

var kkVector = []string{"valueX", "valueY", "valueZ"}
var kkQuaternion = []string{"valueX", "valueY", "valueZ", "valueW"}
var kkScalar = []string{"value"}

func (s *kkScene) binding(t kkTrack) (string, []string, string) {
	const mismatch = "模型与目标对象类型不匹配"
	const unknown = "仅供查询，缺少已核对的编辑规则"
	const closed = "场景中的控制组开关未通过"
	_, indexed := t.Parameters["objectIndex"]
	if t.Owner == "Timeline" && strings.HasPrefix(t.Model, "camera") {
		if indexed {
			return "camera", nil, mismatch
		}
		switch t.Model {
		case "cameraPos", "cameraOPos":
			return "camera", kkVector, ""
		case "cameraRot", "cameraORot":
			return "camera", kkQuaternion, ""
		case "cameraFOV", "cameraOZoom":
			return "camera", kkScalar, ""
		}
		return "camera", nil, unknown
	}
	if t.Target == nil {
		return "other", nil, "缺少已绑定的对象"
	}
	n := s.info.Objects[*t.Target]
	if t.Owner == "MaterialEditor" {
		if n.ObjectType != 0 && n.ObjectType != 1 {
			return "material", nil, mismatch
		}
		p := t.Parameters
		// The installed ME reader looks up all four XML attributes, even empty ones.
		for _, name := range []string{"gameObjectPath", "materialName", "propertyName", "rendererName"} {
			if _, ok := p[name]; !ok {
				return "material", nil, "缺少 ME 属性 " + name
			}
		}
		if p["gameObjectPath"] == "" {
			return "material", nil, "缺少 ME 对象路径"
		}
		if t.Model == "targetEnabled" && p["rendererName"] != "" {
			return "material", kkScalar, ""
		}
		if p["materialName"] == "" || p["propertyName"] == "" {
			return "material", nil, "缺少 ME 材质或属性"
		}
		switch t.Model {
		case "colorProperty":
			return "material", []string{"R", "G", "B", "A"}, ""
		case "floatProperty":
			return "material", kkScalar, ""
		}
		return "material", nil, unknown
	}
	if t.Owner == "Timeline" && strings.HasPrefix(t.Model, "light") {
		if n.ObjectType != 2 {
			return "light", nil, mismatch
		}
		switch t.Model {
		case "lightOnOff", "lightStrength", "lightRange":
			return "light", kkScalar, ""
		case "lightColor":
			return "light", []string{"valueR", "valueG", "valueB", "valueA"}, ""
		}
		return "light", nil, unknown
	}
	domain := "scene"
	switch n.ObjectType {
	case 0:
		domain = "character"
	case 2:
		domain = "light"
	case 5:
		domain = "camera"
	}
	path, guide := t.Parameters["guideObjectPath"]
	if t.Owner != "Timeline" || !guide {
		return domain, nil, unknown
	}
	if n.ObjectType == 1 && path == "" {
		switch t.Model {
		case "guideObjectPos", "guideObjectScale":
			return domain, kkVector, ""
		case "guideObjectRot":
			return domain, kkQuaternion, ""
		}
	}
	// The path and gate tables come from the calibrated KK rig only.
	if n.ObjectType != 0 || s.info.Version != "1.0.4.2" {
		return domain, nil, unknown
	}
	c, _ := n.Fields["character"].(map[string]any)
	for _, ctrl := range s.calibration.FK {
		if path != ctrl.Path || t.Model != "guideObjectRot" {
			continue
		}
		flags, _ := c["active_fk"].([]bool)
		for i, mask := range s.calibration.Parts {
			if c["enable_fk"] == true && i < len(flags) && flags[i] && mask&ctrl.Mask != 0 {
				return domain, kkQuaternion, ""
			}
		}
		return domain, nil, closed
	}
	for _, ctrl := range s.calibration.IK {
		if path != ctrl.Path {
			continue
		}
		flags, _ := c["active_ik"].([]bool)
		for i, on := range flags {
			if c["enable_ik"] == true && on && (1<<i)&ctrl.Mask != 0 {
				if t.Model == "guideObjectPos" {
					return domain, kkVector, ""
				}
				if t.Model == "guideObjectRot" && ctrl.Rotation {
					return domain, kkQuaternion, ""
				}
				return domain, nil, unknown
			}
		}
		return domain, nil, closed
	}
	return domain, nil, unknown
}

type kkKey struct {
	Index      int                 `json:"key"`
	Fields     map[string]string   `json:"fields"`
	Curves     []map[string]string `json:"curve,omitempty"`
	start, end int64
}

// Preserve raw string precision, including non-finite curve tangents.
// Only direct keyframe children count. The owner can add other elements.
func (s *kkScene) keys(ctx context.Context, t kkTrack, offset, limit int) ([]kkKey, error) {
	d := xml.NewDecoder(bytes.NewReader(s.raw[t.start:t.end]))
	keys := []kkKey{}
	depth, ordinal := 0, 0
	var current *kkKey
	for {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		begin := d.InputOffset()
		tok, err := d.Token()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, err
		}
		switch el := tok.(type) {
		case xml.StartElement:
			depth++
			if depth == 2 && el.Name.Local == "keyframe" {
				if ordinal >= offset {
					fields, err := kkAttributes(el)
					if err != nil {
						return nil, err
					}
					current = &kkKey{Index: ordinal, Fields: fields, start: t.start + begin, end: t.start + d.InputOffset()}
				}
				ordinal++
			}
			if current != nil && depth == 3 && el.Name.Local == "curveKeyframe" {
				attrs, err := kkAttributes(el)
				if err != nil {
					return nil, err
				}
				current.Curves = append(current.Curves, attrs)
			}
		case xml.EndElement:
			if depth == 2 && current != nil {
				keys = append(keys, *current)
				if len(keys) == limit {
					return keys, nil
				}
				current = nil
			}
			depth--
		}
	}
	if ordinal != t.Keys {
		return nil, fmt.Errorf("轨 %d 的关键帧总数不匹配", t.Index)
	}
	return keys, nil
}

func (s *kkScene) track(i int) (kkTrack, error) {
	if i < 0 || i >= len(s.tracks) {
		return kkTrack{}, errors.New("轨号越界")
	}
	return s.tracks[i], nil
}

func (s *kkScene) object(i int) kkObject {
	n := s.info.Objects[i]
	row := kkObject{"treeIndex": i, "dictKey": n.DictionaryKey, "kind": n.ObjectType,
		"type": n.TypeLabel, "treePath": n.Path, "position": n.Position, "rotation": n.Rotation,
		"scale": n.Scale, "visible": n.Visible, "children": n.ChildCount}
	switch n.ObjectType {
	case 0:
		c, _ := n.Fields["character"].(map[string]any)
		for _, name := range []string{"enable_fk", "enable_ik", "active_fk", "active_ik"} {
			row[name] = c[name]
		}
	case 1:
		row["asset"] = []int32{n.ItemGroup, n.ItemCategory, n.ItemNumber}
		row["modGUID"] = n.modGUID
	case 2:
		row["light"] = n.Fields["light"]
	case 5:
		row["active"] = n.CameraActive
	}
	return row
}

func (s *kkScene) summary() kkObject {
	byDomain := map[string]int{}
	editable := map[string]int{}
	for _, t := range s.tracks {
		byDomain[t.Domain]++
		if t.Reason == "" {
			editable[t.Domain]++
		}
	}
	info := s.info
	summary := kkObject{"mode": "offline", "sceneVersion": info.Version, "objects": len(info.Objects),
		"objectTypes": info.ObjectTypeCounts, "tracks": len(s.tracks), "keys": info.Timeline.Keyframes,
		"tracksPerDomain": byDomain, "draftTracks": editable, "timelineSHA256": s.hash,
		"environmentComplete": info.Environment.Complete && info.Environment.ParseError == ""}
	if len(s.conflicts) > 0 {
		summary["bindingConflictTracks"] = s.conflicts
		summary["objectTrackEditsBlocked"] = true
	}
	if info.Timeline.DurationKnown {
		summary["durationSeconds"] = info.Timeline.Duration
	}
	return summary
}

func (s *kkScene) environment() (kkObject, error) {
	e := s.info.Environment
	if !e.Complete || e.ParseError != "" {
		return nil, errors.New("场景环境未完整解析")
	}
	cameras := make([]kkObject, 0, len(e.Cameras))
	for _, cam := range e.Cameras {
		v := kkObject{}
		for k, val := range cam {
			if k == "distance" && cam["version"] == int32(1) {
				continue
			}
			v[k] = val
		}
		cameras = append(cameras, v)
	}
	return kkObject{"mapId": e.MapID, "mapTransform": e.MapTransform, "cameras": cameras,
		"lights": e.Lights, "sunLightType": e.SunLightType}, nil
}
