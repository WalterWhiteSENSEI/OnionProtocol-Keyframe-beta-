package desktop

import (
	"bytes"
	"context"
	"path/filepath"
	"slices"
	"testing"
)

func TestKKAIWristSaved(t *testing.T) {
	ctx := context.Background()
	path := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集",
		"22 单侧隔离与双人物回退", "双人物回退", "女预设", "精简", "腕轨冲突", "已有腕轨.png")
	app := &App{}
	if _, err := app.SceneAnalyze(path); err != nil {
		t.Fatal(err)
	}
	source, err := newKKScene(ctx, app.scene.result)
	if err != nil {
		t.Fatal(err)
	}
	source.tracks[0].Enabled = false
	person := source.tracks[0].Target
	target := kkWristTarget{Person: source.info.Objects[*person].DictionaryKey, Path: "cf_t_hand_R(work)", Degrees: 8}
	track := kkTrack{Owner: "Timeline", Model: "guideObjectRot", Enabled: true, Target: person, Keys: 3,
		Domain: "character", Channels: kkQuaternion, Parameters: map[string]string{"guideObjectPath": target.Path}}

	// Non-neutral Y rotation distinguishes a local X rotation from a world X rotation.
	start := [4]float64{0, .6, 0, .8}
	peak := [4]float64{.05580518, .59853843, -.04185388, .79805124}
	var xml bytes.Buffer
	xml.WriteString("<interpolable>")
	for i, q := range [][4]float64{start, peak, start} {
		fields := map[string]string{"time": singleText(float64(i) / 2)}
		for j, name := range kkQuaternion {
			fields[name] = singleText(q[j])
		}
		writeMotionKey(&xml, track, kkKey{Fields: fields, Curves: motionCurve(0, .5, .5)})
	}
	xml.WriteString("</interpolable>")
	saved := *source
	saved.raw = append(slices.Clone(source.raw), xml.Bytes()...)
	track.start, track.end = int64(len(source.raw)), int64(len(saved.raw))
	saved.tracks = []kkTrack{source.tracks[1], track, source.tracks[0]}
	targets := []kkWristTarget{target}
	initial := [][]float64{start[:]}
	if n, err := source.checkWristSaved(ctx, &saved, targets, initial); err != nil || n != 9 {
		t.Fatalf("reordered tracks: keys=%d, err=%v", n, err)
	}
	for _, wrong := range [][][]float64{nil, {nil}, {{0, .6, 0, .8, 0}}, {{0, 0, 0, 1}}} {
		if _, err := source.checkWristSaved(ctx, &saved, targets, wrong); err == nil {
			t.Fatalf("accepted mismatched initial rotation %v", wrong)
		}
	}

	cases := map[string]func(*kkScene){
		"enabled changed":    func(s *kkScene) { s.tracks[2].Enabled = true },
		"missing parameters": func(s *kkScene) { s.tracks[2].Parameters = nil },
		"old keys swapped":   func(s *kkScene) { s.tracks[2].start, s.tracks[2].end = s.tracks[0].start, s.tracks[0].end },
		"wrong person":       func(s *kkScene) { s.tracks[1].Target = s.tracks[0].Target },
		"duplicate":          func(s *kkScene) { s.tracks[0] = track },
		"missing":            func(s *kkScene) { s.tracks = s.tracks[:2] },
		"world axis": func(s *kkScene) {
			s.raw = bytes.Replace(s.raw, []byte(`valueZ="-0.041`), []byte(`valueZ="+0.041`), 1)
		},
		"old curve changed": func(s *kkScene) {
			s.raw = bytes.Replace(s.raw, []byte(`inTangent="0"`), []byte(`inTangent="1"`), 1)
		},
	}
	for name, mutate := range cases {
		t.Run(name, func(t *testing.T) {
			changed := saved
			changed.tracks = slices.Clone(saved.tracks)
			mutate(&changed)
			if _, err := source.checkWristSaved(ctx, &changed, targets, initial); err == nil {
				t.Fatal("accepted altered card")
			}
		})
	}
}
