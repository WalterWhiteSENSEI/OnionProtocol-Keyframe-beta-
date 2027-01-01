package desktop

import (
	"context"
	"path/filepath"
	"slices"
	"testing"
)

// The batch-22 cards isolate exactly one guideObjectRot track per character
// and give both characters the same display name and the same guide path.
const kkGuardGuidePath = "cf_t_hand_L(work)"

func kkGuardInt(v int) *int { return &v }

func kkGuardExpect(t *testing.T, label string, got, want []int) {
	t.Helper()
	if got == nil {
		t.Fatalf("%s: 返回 nil，要求非 nil 切片（期望 %v）", label, want)
	}
	if !slices.Equal(got, want) {
		t.Fatalf("%s: got %v, want %v", label, got, want)
	}
}

func kkGuardTrack(index int, model, owner, path string, target *int, enabled bool, reason string) kkTrack {
	return kkTrack{
		Index: index, Owner: owner, Model: model, Target: target,
		Parameters: map[string]string{"guideObjectPath": path},
		Enabled:    enabled, Reason: reason,
	}
}

// Regression against the eight real batch-22 dual-character cards: female and
// male presets combined with the four bone/ABMX variants. Each card has two
// characters with the same display name, different dictionary keys, and one
// shared guideObjectPath. Only the character's own track may be returned.
func TestKKAIGuardRealDualPersonCards(t *testing.T) {
	base := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集",
		"22 单侧隔离与双人物回退", "双人物回退")
	for _, preset := range []string{"女预设", "男预设"} {
		for _, variant := range []string{"精简", "ABMX", "ABMX与FKIK", "骨骼插件与Az"} {
			t.Run(preset+"/"+variant, func(t *testing.T) {
				card := filepath.Join(base, preset, variant, "腕轨冲突", "已有腕轨.png")
				app := &App{}
				if _, err := app.SceneAnalyze(card); err != nil {
					t.Fatal(err)
				}
				s, err := newKKScene(context.Background(), app.scene.result)
				if err != nil {
					t.Fatal(err)
				}
				if len(s.info.Objects) != 2 || len(s.tracks) != 2 {
					t.Fatalf("对象/轨道数 = %d/%d，期望 2/2", len(s.info.Objects), len(s.tracks))
				}
				keys := make([]int32, 0, 2)
				names := make([]string, 0, 2)
				for _, o := range s.info.Objects {
					if o.ObjectType != 0 {
						t.Fatalf("期望纯人物场景，发现对象类型 %d", o.ObjectType)
					}
					keys = append(keys, o.DictionaryKey)
					names = append(names, o.Name)
				}
				if keys[0] == keys[1] {
					t.Fatalf("两个角色字典键相同：%v", keys)
				}
				if names[0] == "" || names[0] != names[1] {
					t.Fatalf("第22批双人物应同名，得到 %q / %q", names[0], names[1])
				}
				// Independently derive each character's track from the card.
				want := map[int32][]int{}
				paths := map[int32]string{}
				for i, tr := range s.tracks {
					if tr.Model != "guideObjectRot" {
						t.Fatalf("轨 %d 模型 = %q，期望 guideObjectRot", i, tr.Model)
					}
					if tr.Target == nil || *tr.Target < 0 || *tr.Target >= len(s.info.Objects) {
						t.Fatalf("轨 %d 目标无效：%v", i, tr.Target)
					}
					key := s.info.Objects[*tr.Target].DictionaryKey
					want[key] = append(want[key], i)
					paths[key] = tr.Parameters["guideObjectPath"]
				}
				for _, key := range keys {
					if len(want[key]) != 1 {
						t.Fatalf("字典键 %d 的 guideObjectRot 轨 = %v，期望恰好 1 条", key, want[key])
					}
					path := paths[key]
					if path != kkGuardGuidePath {
						t.Fatalf("字典键 %d 的 guideObjectPath = %q，期望 %q", key, path, kkGuardGuidePath)
					}
					got := s.trackConflicts(key, path)
					kkGuardExpect(t, "字典键定位", got, want[key])
					// The other same-named character's track must not leak in.
					for _, other := range keys {
						if other == key {
							continue
						}
						for _, idx := range want[other] {
							if slices.Contains(got, idx) {
								t.Fatalf("字典键 %d 误伤字典键 %d 的轨 %d：%v", key, other, idx, got)
							}
						}
					}
				}
				// A display-name matcher would select both tracks for either
				// character; the dictionary-key lookup selects only one.
				displayHits := 0
				for _, tr := range s.tracks {
					if tr.Target != nil && s.info.Objects[*tr.Target].Name == names[0] {
						displayHits++
					}
				}
				if displayHits != 2 {
					t.Fatalf("按显示名匹配应同时命中两条轨，实际 %d", displayHits)
				}
				// Opposite-side path isolation: this path is absent from the
				// card, so nothing may be returned (and the slice stays non-nil).
				kkGuardExpect(t, "异侧路径", s.trackConflicts(keys[0], "cf_j_arm00_L"), []int{})
				t.Logf("keys=%v sameName=%q path=%q want=%v", keys, names[0], kkGuardGuidePath, want)
			})
		}
	}
}

func TestKKAIGuardSynthetic(t *testing.T) {
	t.Run("空输入与非nil空切片", func(t *testing.T) {
		var nilScene *kkScene
		kkGuardExpect(t, "nil 场景", nilScene.trackConflicts(0, "cf_j_arm00_R"), []int{})
		noInfo := &kkScene{tracks: []kkTrack{
			kkGuardTrack(0, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
		}}
		kkGuardExpect(t, "nil info", noInfo.trackConflicts(0, "cf_j_arm00_R"), []int{})
		empty := &kkScene{info: &sceneAnalysis{}}
		kkGuardExpect(t, "空轨道", empty.trackConflicts(0, "cf_j_arm00_R"), []int{})
		kkGuardExpect(t, "空路径", empty.trackConflicts(0, ""), []int{})
	})

	t.Run("同名异人", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0, Name: "同名"},
			{DictionaryKey: 20, ObjectType: 0, Name: "同名"},
		}}}
		s.tracks = []kkTrack{
			kkGuardTrack(0, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(1, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(1), true, ""),
		}
		kkGuardExpect(t, "字典键 10", s.trackConflicts(10, "cf_j_arm00_R"), []int{0})
		kkGuardExpect(t, "字典键 20", s.trackConflicts(20, "cf_j_arm00_R"), []int{1})
	})

	t.Run("异侧路径", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0},
			{DictionaryKey: 20, ObjectType: 0},
		}}}
		s.tracks = []kkTrack{
			kkGuardTrack(0, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(1, "guideObjectRot", "Timeline", "cf_j_arm00_L", kkGuardInt(0), true, ""),
			kkGuardTrack(2, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(1), true, ""),
			kkGuardTrack(3, "guideObjectRot", "Timeline", "cf_j_arm00_L", kkGuardInt(1), true, ""),
		}
		kkGuardExpect(t, "10 R", s.trackConflicts(10, "cf_j_arm00_R"), []int{0})
		kkGuardExpect(t, "10 L", s.trackConflicts(10, "cf_j_arm00_L"), []int{1})
		kkGuardExpect(t, "20 R", s.trackConflicts(20, "cf_j_arm00_R"), []int{2})
		kkGuardExpect(t, "20 L", s.trackConflicts(20, "cf_j_arm00_L"), []int{3})
	})

	t.Run("禁用与受阻仍返回", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0},
		}}}
		s.tracks = []kkTrack{
			kkGuardTrack(0, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), false, ""),
			kkGuardTrack(1, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, "轨道已禁用"),
			kkGuardTrack(2, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), false, "模型与目标对象类型不匹配"),
			kkGuardTrack(3, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
		}
		kkGuardExpect(t, "禁用/受阻", s.trackConflicts(10, "cf_j_arm00_R"), []int{0, 1, 2, 3})
	})

	t.Run("重复轨按原顺序", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0},
			{DictionaryKey: 20, ObjectType: 0},
		}}}
		s.tracks = []kkTrack{
			kkGuardTrack(0, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(1, "guideObjectRot", "Timeline", "cf_j_arm00_L", kkGuardInt(0), true, ""),
			kkGuardTrack(2, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(3, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(1), true, ""),
			kkGuardTrack(4, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(5, "guideObjectRot", "Timeline", "cf_j_arm00_L", kkGuardInt(0), true, ""),
		}
		kkGuardExpect(t, "10 R 重复", s.trackConflicts(10, "cf_j_arm00_R"), []int{0, 2, 4})
		kkGuardExpect(t, "20 R", s.trackConflicts(20, "cf_j_arm00_R"), []int{3})
	})

	t.Run("空Target与无效Target", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0},
			{DictionaryKey: 20, ObjectType: 0},
		}}}
		s.tracks = []kkTrack{
			kkGuardTrack(0, "guideObjectRot", "Timeline", "cf_j_arm00_R", nil, true, ""),
			kkGuardTrack(1, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(-1), true, ""),
			kkGuardTrack(2, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(2), true, ""),
			kkGuardTrack(3, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(99), true, ""),
			kkGuardTrack(4, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(5, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(1), true, ""),
		}
		kkGuardExpect(t, "10 R", s.trackConflicts(10, "cf_j_arm00_R"), []int{4})
		kkGuardExpect(t, "20 R", s.trackConflicts(20, "cf_j_arm00_R"), []int{5})
	})

	t.Run("模型或路径不匹配", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0},
		}}}
		s.tracks = []kkTrack{
			kkGuardTrack(0, "guideObjectPos", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(1, "guideObjectRot", "Timeline", "cf_j_arm00_L", kkGuardInt(0), true, ""),
			kkGuardTrack(2, "guideObjectScale", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(3, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
		}
		kkGuardExpect(t, "模型/路径", s.trackConflicts(10, "cf_j_arm00_R"), []int{3})
	})

	t.Run("不要求Owner为Timeline", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0},
		}}}
		s.tracks = []kkTrack{
			kkGuardTrack(0, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(1, "guideObjectRot", "MaterialEditor", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(2, "guideObjectRot", "", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(3, "guideObjectRot", "Other", "cf_j_arm00_R", kkGuardInt(0), true, ""),
		}
		kkGuardExpect(t, "Owner 最小条件", s.trackConflicts(10, "cf_j_arm00_R"), []int{0, 1, 2, 3})
	})

	t.Run("返回切片下标而非TrackIndex", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0},
		}}}
		s.tracks = []kkTrack{
			kkGuardTrack(7, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(-2, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
			kkGuardTrack(0, "guideObjectRot", "Timeline", "cf_j_arm00_R", kkGuardInt(0), true, ""),
		}
		kkGuardExpect(t, "切片下标", s.trackConflicts(10, "cf_j_arm00_R"), []int{0, 1, 2})
	})

	t.Run("nil参数映射与无冲突", func(t *testing.T) {
		s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
			{DictionaryKey: 10, ObjectType: 0},
		}}}
		s.tracks = []kkTrack{
			{Index: 0, Owner: "Timeline", Model: "guideObjectRot", Target: kkGuardInt(0), Enabled: true},
		}
		kkGuardExpect(t, "nil Parameters", s.trackConflicts(10, "cf_j_arm00_R"), []int{})
		// No track matches this other person; the empty result stays non-nil.
		kkGuardExpect(t, "无冲突", s.trackConflicts(99, "cf_j_arm00_R"), []int{})
	})
}

// Positive/negative control: the matching identity is the dictionary key. In
// this synthetic scene tree slot 0 holds dictionary key 1 and tree slot 1
// holds dictionary key 0. A treeIndex-based matcher would pick the wrong
// person's track, and a display-name matcher would pick both.
func TestKKAIGuardIgnoresDisplayNameAndTreeIndex(t *testing.T) {
	s := &kkScene{info: &sceneAnalysis{Objects: []sceneObject{
		{DictionaryKey: 1, ObjectType: 0, Name: "同名"},
		{DictionaryKey: 0, ObjectType: 0, Name: "同名"},
	}}}
	const path = "cf_j_arm00_R"
	s.tracks = []kkTrack{
		kkGuardTrack(0, "guideObjectRot", "Timeline", path, kkGuardInt(0), true, ""),
		kkGuardTrack(1, "guideObjectRot", "Timeline", path, kkGuardInt(1), true, ""),
	}
	// Positive: dictionary key 0 lives at tree slot 1, so only track 1 matches;
	// dictionary key 1 lives at tree slot 0, so only track 0 matches.
	byKey0 := s.trackConflicts(0, path)
	kkGuardExpect(t, "字典键 0", byKey0, []int{1})
	byKey1 := s.trackConflicts(1, path)
	kkGuardExpect(t, "字典键 1", byKey1, []int{0})
	for _, idx := range append(slices.Clone(byKey0), byKey1...) {
		target := s.tracks[idx].Target
		if target == nil || *target < 0 || *target >= len(s.info.Objects) {
			t.Fatalf("轨 %d 目标无效：%v", idx, target)
		}
	}
	// Negative 1: both characters share the display name, so matching by it
	// would select both tracks for either person.
	display := []int{}
	for i, tr := range s.tracks {
		if tr.Target != nil && s.info.Objects[*tr.Target].Name == "同名" {
			display = append(display, i)
		}
	}
	if !slices.Equal(display, []int{0, 1}) {
		t.Fatalf("显示名匹配应命中两条轨，实际 %v", display)
	}
	// Negative 2: using the dictionary key as a treeIndex would map key 0 to
	// track 0, whose target is actually the other character (dictionary key 1).
	tree := []int{}
	for i, tr := range s.tracks {
		if tr.Target != nil && *tr.Target == 0 {
			tree = append(tree, i)
		}
	}
	if !slices.Equal(tree, []int{0}) {
		t.Fatalf("treeIndex 0 应命中轨 0，实际 %v", tree)
	}
	if slices.Equal(byKey0, tree) {
		t.Fatalf("字典键 0 被误当作 treeIndex 0：%v", byKey0)
	}
}
