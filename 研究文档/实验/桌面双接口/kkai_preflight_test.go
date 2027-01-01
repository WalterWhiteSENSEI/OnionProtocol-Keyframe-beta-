package desktop

import (
	"context"
	"path/filepath"
	"testing"
)

func TestKKAIPreflightProtectsOriginal(t *testing.T) {
	path := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集",
		"22 单侧隔离与双人物回退", "双人物回退", "女预设", "精简", "腕轨冲突", "已有腕轨.png")
	app := &App{}
	if _, err := app.SceneAnalyze(path); err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	s, err := newKKScene(ctx, app.scene.result)
	if err != nil {
		t.Fatal(err)
	}
	track := s.tracks[0]
	edit := kkEdit{Track: 0, Key: 1, Values: []float64{0, 0, 0, 1}}
	if _, _, err := s.draft(ctx, kkProposal{Changes: []kkEdit{edit}}); err != nil {
		t.Fatal("unique existing key must remain editable", err)
	}
	duplicate := track
	duplicate.Index = len(s.tracks)
	duplicate.Enabled = false
	duplicate.Reason = "轨道已禁用"
	s.tracks = append(s.tracks, duplicate)
	if _, _, err := s.draft(ctx, kkProposal{Changes: []kkEdit{edit}}); err == nil {
		t.Fatal("ambiguous controller edit accepted")
	}
	target := kkRotationTarget{s.info.Objects[*track.Target].DictionaryKey, track.Parameters["guideObjectPath"]}
	request := kkPreflight{Targets: []kkRotationTarget{target}, IncludeRollback: true}
	t.Setenv("KKAI_ROLLBACK_LOG", "")
	if _, err := s.preflight(request); err == nil {
		t.Fatal("missing recording accepted")
	}
	request.IncludeRollback = false
	s.conflicts = []int{0}
	if _, err := s.preflight(request); err == nil {
		t.Fatal("ambiguous object ranks accepted")
	}
}
