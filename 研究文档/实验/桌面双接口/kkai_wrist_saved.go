package desktop

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"maps"
	"math"
	"strconv"
)

// objectIndex is a rank in Studio's sorted dictionary, not a tree index.
// Distinguish camera, plugin and disabled tracks even when their paths coincide.
type kkSavedBinding struct {
	owner, model, params string
	enabled              bool
}

func (s *kkScene) savedBinding(t kkTrack) (kkSavedBinding, error) {
	params := t.Parameters
	if t.Target != nil {
		if *t.Target < 0 || *t.Target >= len(s.info.Objects) || params == nil {
			return kkSavedBinding{}, errors.New("原轨目标索引或参数缺失")
		}
		params = maps.Clone(params)
		params["objectIndex"] = strconv.Itoa(int(s.info.Objects[*t.Target].DictionaryKey))
	} else if _, indexed := params["objectIndex"]; indexed {
		return kkSavedBinding{}, errors.New("原轨对象未绑定")
	}
	raw, err := json.Marshal(params)
	return kkSavedBinding{t.Owner, t.Model, string(raw), t.Enabled}, err
}

func (s *kkScene) checkWristSaved(ctx context.Context, saved *kkScene, targets []kkWristTarget, initial [][]float64) (int, error) {
	if s == nil || saved == nil || s.info == nil || saved.info == nil ||
		len(targets) == 0 || len(initial) != len(targets) || len(saved.tracks) != len(s.tracks)+len(targets) ||
		len(saved.conflicts) != 0 || len(s.conflicts) != 0 {
		return 0, errors.New("另存轨数或绑定异常")
	}
	objects := make(map[int32]int32)
	for _, obj := range s.info.Objects {
		objects[obj.DictionaryKey] = obj.ObjectType
	}
	if len(objects) != len(s.info.Objects) || len(objects) != len(saved.info.Objects) {
		return 0, errors.New("对象数量变化或字典键重复")
	}
	for _, obj := range saved.info.Objects {
		if kind, ok := objects[obj.DictionaryKey]; !ok || kind != obj.ObjectType {
			return 0, errors.New("另存对象的字典键或类型变化")
		}
		delete(objects, obj.DictionaryKey)
	}

	added := make(map[int]int)
	for index, target := range targets {
		matches := saved.trackConflicts(target.Person, target.Path)
		if len(matches) != 1 || len(s.trackConflicts(target.Person, target.Path)) != 0 {
			return 0, fmt.Errorf("人物 %d 腕轨 %s 缺失或冲突", target.Person, target.Path)
		}
		added[matches[0]] = index
	}
	if len(added) != len(targets) {
		return 0, errors.New("新增腕轨重复")
	}

	originals := make(map[kkSavedBinding]kkTrack)
	for _, t := range s.tracks {
		binding, err := s.savedBinding(t)
		if err != nil {
			return 0, err
		}
		if _, exists := originals[binding]; exists {
			return 0, fmt.Errorf("原轨 %d 绑定重复", t.Index)
		}
		originals[binding] = t
	}
	count := 0
	for i, track := range saved.tracks {
		keys, err := saved.keys(ctx, track, 0, track.Keys+1)
		if err != nil {
			return 0, err
		}
		count += len(keys)
		if index, ok := added[i]; ok {
			target := targets[index]
			if _, err := saved.trackID(track); err != nil || track.Domain != "character" {
				return 0, fmt.Errorf("新增腕轨 %d 未启用或控制器无效", i)
			}
			if err := checkWristKeys(keys, target.Degrees, initial[index]); err != nil {
				return 0, fmt.Errorf("人物 %d 腕轨 %s: %w", target.Person, target.Path, err)
			}
			continue
		}
		binding, err := saved.savedBinding(track)
		if err != nil {
			return 0, err
		}
		original, ok := originals[binding]
		if !ok || original.Keys != len(keys) {
			return 0, fmt.Errorf("另存轨 %d 的绑定、启用状态或键数变化", i)
		}
		delete(originals, binding)
		before, err := s.keys(ctx, original, 0, original.Keys+1)
		if err != nil {
			return 0, err
		}
		for j, key := range keys {
			// Some owners use text or boolean fields; compare those verbatim.
			if (!maps.Equal(key.Fields, before[j].Fields) && !sameSingles(key.Fields, before[j].Fields)) ||
				!sameMotionCurve(key.Curves, before[j].Curves) {
				return 0, fmt.Errorf("原轨 %d 第 %d 键或曲线变化", original.Index, j)
			}
		}
	}
	return count, nil
}

func checkWristKeys(keys []kkKey, degrees float64, initial []float64) error {
	if len(keys) != 3 || len(initial) != 4 {
		return errors.New("需要三个腕部旋转键和起始四元数")
	}
	ease := motionCurve(0, .5, .5)
	var q [3][4]float64
	for i, key := range keys {
		time, err := strconv.ParseFloat(key.Fields["time"], 32)
		if err != nil || len(key.Fields) != 5 || time != float64(i)/2 || !sameMotionCurve(key.Curves, ease) {
			return fmt.Errorf("键 %d 时刻或缓动曲线不符", i)
		}
		var norm float64
		for j, channel := range kkQuaternion {
			v, err := strconv.ParseFloat(key.Fields[channel], 32)
			if err != nil {
				return fmt.Errorf("键 %d 缺少有效通道 %s", i, channel)
			}
			q[i][j] = v
			norm += v * v
		}
		if !(math.Abs(norm-1) < 1e-5) {
			return fmt.Errorf("键 %d 四元数无效", i)
		}
	}
	// q0 * AngleAxis(degrees, local X). q and -q represent the same pose.
	sin, cos := math.Sincos(degrees * math.Pi / 360)
	x, y, z, w := initial[0], initial[1], initial[2], initial[3]
	peak := [4]float64{x*cos + w*sin, y*cos + z*sin, z*cos - y*sin, w*cos - x*sin}
	for i, expected := range [][]float64{initial, peak[:], initial} {
		var direct, flipped float64
		for j, v := range expected {
			delta, sum := q[i][j]-v, q[i][j]+v
			direct += delta * delta
			flipped += sum * sum
		}
		if !(math.Min(direct, flipped) < 1e-10) {
			return fmt.Errorf("键 %d 起姿或局部偏转不符", i)
		}
	}
	return nil
}
