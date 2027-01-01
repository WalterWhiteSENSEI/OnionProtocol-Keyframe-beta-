package desktop

import (
	"crypto/sha256"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
)

type kkRotationTarget struct {
	Person int32  `json:"dictKey"`
	Path   string `json:"guideObjectPath"`
}

type kkPreflight struct {
	Targets         []kkRotationTarget `json:"targets"`
	IncludeRollback bool               `json:"includeRollback,omitempty"`
}

type kkRotationCheck struct {
	kkRotationTarget
	Tracks  []int  `json:"existingTracks"`
	Blocked string `json:"blocked,omitempty"`
}

// A free path is useful only if this card enables the corresponding FK/IK group.
func (s *kkScene) preflight(in kkPreflight) (kkObject, error) {
	if len(in.Targets) < 1 || len(in.Targets) > 64 {
		return nil, errors.New("每次预检接受 1 至 64 条人物旋转轨")
	}
	if len(s.conflicts) > 0 {
		return nil, errors.New("场景对象索引存在类型冲突，需先核对绑定")
	}
	people := make(map[int32]int)
	for i, n := range s.info.Objects {
		if n.ObjectType != 0 {
			continue
		}
		if _, found := people[n.DictionaryKey]; found {
			return nil, errors.New("人物字典键重复")
		}
		people[n.DictionaryKey] = i
	}
	seen := make(map[kkRotationTarget]bool)
	checks := make([]kkRotationCheck, 0, len(in.Targets))
	allowed := true
	for _, target := range in.Targets {
		index, found := people[target.Person]
		if !found || target.Path == "" {
			return nil, errors.New("人物字典键或控制器路径无效")
		}
		if seen[target] {
			return nil, errors.New("同一批中重复指定人物和控制器")
		}
		seen[target] = true
		track := kkTrack{Target: &index, Owner: "Timeline", Model: "guideObjectRot",
			Parameters: map[string]string{"guideObjectPath": target.Path}}
		_, _, reason := s.binding(track)
		ids := s.trackConflicts(target.Person, target.Path)
		if len(ids) != 0 {
			reason = "已有旋转轨"
		}
		checks = append(checks, kkRotationCheck{target, ids, reason})
		if reason != "" {
			allowed = false
		}
	}
	result := kkObject{"mode": "offline", "timelineSHA256": s.hash, "canAddAll": allowed, "checks": checks}
	if in.IncludeRollback {
		receipt, err := s.rollbackHistory()
		if err != nil {
			return nil, err
		}
		result["recordedRollback"] = receipt
	}
	return result, nil
}

// The host selects a recording. The model can only ask about the current card.
func (s *kkScene) rollbackHistory() (kkObject, error) {
	log := os.Getenv("KKAI_ROLLBACK_LOG")
	if !filepath.IsAbs(log) {
		return nil, errors.New("未指定回退记录的绝对路径")
	}
	f, err := os.Open(log)
	if err != nil {
		return nil, errors.New("回退记录不可用")
	}
	defer f.Close()
	card, err := s.info.input.open()
	if err != nil {
		return nil, errors.New("当前场景卡不可用")
	}
	defer card.Close()
	digest := sha256.New()
	if _, err := io.Copy(digest, card); err != nil {
		return nil, errors.New("读取场景卡失败")
	}
	receipt, err := kkRollbackReceipt(f, fmt.Sprintf("%x", digest.Sum(nil)))
	if err != nil {
		return nil, fmt.Errorf("回退记录与当前卡不匹配或记录不完整: %w", err)
	}
	return receipt, s.current()
}

// Existing-key edits are intentional. A second track for the same controller
// makes the playback result ambiguous even when one track is disabled.
func (s *kkScene) checkRotationTrack(t kkTrack) error {
	if t.Model != "guideObjectRot" || t.Domain != "character" {
		return nil
	}
	id, err := s.trackID(t)
	if err != nil {
		return err
	}
	ids := s.trackConflicts(id.person, id.path)
	if len(ids) != 1 || ids[0] != t.Index {
		return errors.New("人物控制器未唯一绑定到拟编辑的轨道")
	}
	return nil
}
