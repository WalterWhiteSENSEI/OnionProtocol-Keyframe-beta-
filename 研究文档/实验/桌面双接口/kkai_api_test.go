package desktop

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"sync/atomic"
	"testing"
)

// An HTTP fixture exercises the real Wails method, SDK and original scene
// reader. Only the provider's choices are scripted.
func TestKKAIEmbedded(t *testing.T) {
	source := os.Getenv("KKAI_TEST_SCENE")
	if source == "" {
		t.Skip("requires indexed S01")
	}
	testEmbeddedDraft(t, source, embeddedCase{
		name: "S01", prompt: "核对首个 FOV 键，制作 32 度的离线草稿",
		query: `{"track":2,"limit":1}`, witness: `"value":"23"`,
		changes: []kkEdit{{Track: 2, Key: 0, Values: []float64{32}}},
		digest:  "10019560169baee0ddb8c59c0535212e946ec59246e3793d0c1c24fe0617d80f",
	})
}

func TestKKAIArmCard(t *testing.T) {
	source := filepath.Join("..", "..", "..", "研究文档", "实验", "时间轴实机", "双人物卡", "arm-card.png")
	// Repeat the recorded t=0.46875 pair at t=0.5. The stdio fixture
	// independently derives these two rotations from the card.
	testEmbeddedDraft(t, source, embeddedCase{
		name: "arm-card", prompt: "把肩肘第 15 号键的姿态保持到第 16 号键，生成草稿",
		query: `{"track":0,"offset":15,"limit":2}`, witness: `"time":"0.46875"`,
		changes: []kkEdit{
			{Track: 0, Key: 16, Values: []float64{4.202302e-7, 0.101225622, 0.00367401354, -0.9948568}},
			{Track: 1, Key: 16, Values: []float64{4.172325e-6, -0.08668627, -0.2213377, -0.9713368}},
		},
		digest: "daedf8f9cc3c74f1ebe1f71183b397e3d6ad4a2131c83169d33b8521db5abf54",
	})
}

// In this card objectIndex 0 is treeIndex 4. The other character owns
// the first track with the same elbow path.
func TestKKAIJointCard(t *testing.T) {
	source := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集", "07 联合标定", "多人物整场景", "联合场景.png")
	testEmbeddedDraft(t, source, embeddedCase{
		name: "joint-card", prompt: "只修改原点人物的右肩肘第 16 号键，沿用第 15 号键的姿态",
		query: `{"track":1,"offset":15,"limit":2}`, witness: `"time":"0.46875"`,
		changes: []kkEdit{
			{Track: 1, Key: 16, Values: []float64{4.202302e-7, 0.101225622, 0.00367401354, -0.9948568}},
			{Track: 2, Key: 16, Values: []float64{4.172325e-6, -0.08668627, -0.2213377, -0.9713368}},
		},
		digest: "65d299276131fdae3037663863c653e3f6517bbbdb8dcc3a11e428cd8a0f7734",
	})
}

type embeddedCase struct {
	name, prompt, query, witness, digest string
	changes                              []kkEdit
}

func testEmbeddedDraft(t *testing.T, source string, tc embeddedCase) {
	t.Helper()
	card, err := os.ReadFile(source)
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "fixture.png")
	if err = os.WriteFile(path, card, 0600); err != nil {
		t.Fatal(err)
	}
	app := &App{}
	view, err := app.SceneAnalyze(path)
	if err != nil {
		t.Fatal(err)
	}
	var rounds atomic.Int32
	request := kkProposal{Changes: tc.changes}
	fixture := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var data struct {
			Model    string
			Messages []kkMessage
			Tools    []struct{ Function struct{ Name string } }
		}
		if r.Method != "POST" || r.URL.Path != "/v1/chat/completions" || r.Header.Get("Authorization") != "Bearer local-fixture" {
			t.Error("unexpected model request")
		}
		if json.NewDecoder(r.Body).Decode(&data) != nil || len(data.Tools) != 7 || data.Model != "fixture" || len(data.Messages) < 2 {
			t.Error("missing tools, model or messages")
			w.WriteHeader(400)
			return
		}
		response := kkMessage{Role: "assistant"}
		step := rounds.Add(1)
		if step == 1 {
			for i, name := range []string{"kkai_scene", "kkai_keys"} {
				var call kkModelCall
				call.ID = name
				call.Type = "function"
				call.Function.Name = name
				call.Function.Arguments = []string{"{}", tc.query}[i]
				response.Calls = append(response.Calls, call)
			}
		} else if step == 2 {
			if len(data.Messages) != 5 || data.Messages[3].CallID != "kkai_scene" || data.Messages[4].CallID != "kkai_keys" ||
				!bytes.Contains([]byte(data.Messages[4].Content), []byte(tc.witness)) {
				t.Error("wrong key feedback")
			}
			var call kkModelCall
			call.ID = "draft-1"
			call.Type = "function"
			call.Function.Name = "kkai_draft"
			args, _ := json.Marshal(request)
			call.Function.Arguments = string(args)
			response.Calls = []kkModelCall{call}
		} else {
			if len(data.Messages) != 7 || data.Messages[6].CallID != "draft-1" || !bytes.Contains([]byte(data.Messages[6].Content), []byte("draftSHA256")) {
				t.Error("missing draft feedback")
			}
			response.Content = "fixture finished"
		}
		json.NewEncoder(w).Encode(kkObject{"choices": []kkObject{{"message": response}}})
	}))
	defer fixture.Close()
	t.Setenv("KKAI_LLM_ENDPOINT", fixture.URL+"/v1/chat/completions")
	t.Setenv("KKAI_LLM_MODEL", "fixture")
	t.Setenv("KKAI_LLM_API_KEY", "local-fixture")
	if _, err = app.KKAIAsk("expired", "fixture"); err == nil {
		t.Fatal("accepted stale scene")
	}
	reply, err := app.KKAIAsk(view.ID, tc.prompt)
	if err != nil {
		t.Fatal(err)
	}
	if rounds.Load() != 3 || len(reply.Drafts) != 1 || reply.Answer != "fixture finished" ||
		!slices.Equal(reply.Calls, []string{"kkai_scene", "kkai_keys", "kkai_draft"}) {
		t.Fatal("wrong call sequence")
	}
	var proposal kkDraft
	if err = json.Unmarshal(reply.Drafts[0], &proposal); err != nil {
		t.Fatal(err)
	}
	s, err := newKKScene(context.Background(), app.scene.result)
	if err != nil {
		t.Fatal(err)
	}
	draft, raw, err := s.draft(context.Background(), proposal.Request)
	if err != nil || draft.Output != proposal.Output || draft.Source != proposal.Source ||
		draft.Output != tc.digest || len(draft.Changes) != len(tc.changes) {
		t.Fatal("wrong draft digest", err)
	}
	exported := filepath.Join(t.TempDir(), "review.xml")
	if err = s.saveXML(exported, raw); err != nil {
		t.Fatal(err)
	}
	if err = s.saveXML(exported, s.raw); err == nil {
		t.Fatal("draft replaced an existing file")
	}
	if got, err := os.ReadFile(exported); err != nil || !bytes.Equal(raw, got) {
		t.Fatal("export does not match draft")
	}
	if tc.name == "S01" {
		if len(s.raw) != len(raw) {
			t.Fatal("unexpected XML size change")
		}
		diff := 0
		for i, b := range s.raw {
			if raw[i] != b {
				diff++
			}
		}
		if diff != 2 {
			t.Fatal("changed unrelated XML")
		}
	}
	t.Logf("%s, HTTP rounds=%d tools=%v edits=%d draft=%s", tc.name, rounds.Load(), reply.Calls, len(draft.Changes), draft.Output)
	if err = os.WriteFile(path, card[:len(card)-1], 0600); err != nil {
		t.Fatal(err)
	}
	if _, err = app.KKAIAsk(view.ID, "fixture"); err == nil || rounds.Load() != 3 {
		t.Fatal("accepted changed source")
	}
}

// Replay the real mixed snapshots, where tracks can be an array or a count.
// This test needs neither the Studio installation nor an HTTP provider.
func TestKKAIStudioReadback(t *testing.T) {
	base := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集")
	app := &App{}
	if _, err := app.SceneAnalyze(filepath.Join(base, "07 联合标定", "多人物整场景", "联合场景.png")); err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	scene, err := newKKScene(ctx, app.scene.result)
	if err != nil {
		t.Fatal(err)
	}
	dir := filepath.Join(base, "08 桌面执行")
	read := func(name string) []byte {
		t.Helper()
		data, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil {
			t.Fatal(err)
		}
		return data
	}
	var report struct {
		Copy    kkDraft
		Receipt struct{ Batch, CardSHA256 string }
	}
	if err := json.Unmarshal(read("执行回执.json"), &report); err != nil {
		t.Fatal(err)
	}
	draft, _, err := scene.draft(ctx, report.Copy.Request)
	if err != nil {
		t.Fatal(err)
	}
	folder := filepath.Join(t.TempDir(), report.Receipt.Batch, "rebind")
	if err := os.MkdirAll(folder, 0700); err != nil {
		t.Fatal(err)
	}
	log := read(filepath.Join("外部调用", "observations.jsonl"))
	var run kkStudio
	if err := json.Unmarshal(bytes.SplitN(log, []byte{'\n'}, 2)[0], &run); err != nil {
		t.Fatal(err)
	}
	write := func(name string, data []byte) {
		t.Helper()
		if err := os.WriteFile(filepath.Join(folder, name), data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	write("observations.jsonl", log)
	write("edited.png", read(filepath.Join("外部调用", "edited.png")))
	got, err := run.readback(ctx, scene, draft, folder)
	if err != nil || got["keys"] != 67 || got["cardSHA256"] != report.Receipt.CardSHA256 {
		t.Fatal("recorded receipt rejected", err)
	}
	// A different valid save, with its own matching card hash, must still
	// fail the per-person, per-key check against the requested changes.
	other := read(filepath.Join("内置调用", "edited.png"))
	write("edited.png", other)
	write("observations.jsonl", bytes.ReplaceAll(log, []byte(report.Receipt.CardSHA256), []byte(kkHash(other))))
	if _, err := run.readback(ctx, scene, draft, folder); err == nil || !strings.Contains(err.Error(), "第 16 键不符") {
		t.Fatal("expected a key mismatch", err)
	}
}

func TestKKAIPairReadback(t *testing.T) {
	dir := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集", "09 双预设混合轨")
	ctx := context.Background()
	load := func(name, card string) *kkScene {
		t.Helper()
		app := &App{}
		if _, err := app.SceneAnalyze(filepath.Join(dir, name, card)); err != nil {
			t.Fatal(err)
		}
		s, err := newKKScene(ctx, app.scene.result)
		if err != nil {
			t.Fatal(err)
		}
		return s
	}
	source := load("原卡", "pair.png")
	saved := load("重试", "edited.png")
	data, err := os.ReadFile(filepath.Join(dir, "执行回执.json"))
	if err != nil {
		t.Fatal(err)
	}
	var report struct{ Draft kkDraft }
	if err = json.Unmarshal(data, &report); err != nil {
		t.Fatal(err)
	}
	draft, _, err := source.draft(ctx, report.Draft.Request)
	if err != nil || draft.Output != report.Draft.Output {
		t.Fatal("双人草稿摘要错误", err)
	}
	if count, err := source.checkSaved(ctx, saved, draft); err != nil || count != 15 {
		t.Fatal("五轨另存卡复读失败", count, err)
	}

	// 保持两条肩轨的路径相同，只交换所绑定的人物。
	var shoulders []*kkTrack
	for i := range saved.tracks {
		track := &saved.tracks[i]
		if strings.HasSuffix(track.Parameters["guideObjectPath"], "/cf_j_arm00_R") {
			shoulders = append(shoulders, track)
		}
	}
	if len(shoulders) != 2 {
		t.Fatal("缺少肩轨")
	}
	a, b := shoulders[0], shoulders[1]
	a.Target, b.Target = b.Target, a.Target
	if _, err := source.checkSaved(ctx, saved, draft); err == nil {
		t.Fatal("同路径肩轨错绑未检出")
	}
	a.Target, b.Target = b.Target, a.Target
	for i := range draft.Changes {
		change := &draft.Changes[i]
		if change.Track.Model == "cameraFOV" {
			change.After = []string{"41"}
			if _, err := source.checkSaved(ctx, saved, draft); err == nil || !strings.Contains(err.Error(), "cameraFOV") {
				t.Fatal("镜头错键未检出", err)
			}
			return
		}
	}
	t.Fatal("缺少全局变焦轨")
}

func TestKKAIMotionTimesAndCurves(t *testing.T) {
	keys := []kkKey{
		{Fields: map[string]string{"time": "0"}},
		{Fields: map[string]string{"time": "0.5"}},
		{Fields: map[string]string{"time": "1"}},
	}
	// Reconstruct the real curve segments, including the extra key at
	// 0.5 seconds on the return from a 0.375-second peak.
	for _, sample := range []struct {
		name  string
		peak  float64
		count int
	}{{"中立", .5, 39}, {"弯肘", .375, 44}} {
		app := &App{}
		card := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集", "10 连续腕位", sample.name, "重试", "edited.png")
		if _, err := app.SceneAnalyze(card); err != nil {
			t.Fatal(err)
		}
		ctx := context.Background()
		scene, err := newKKScene(ctx, app.scene.result)
		if err != nil {
			t.Fatal(err)
		}
		tracks, err := scene.boundTracks(ctx)
		if err != nil || len(tracks) != 5 || scene.info.Timeline.Keyframes != sample.count {
			t.Fatal("轨道或键数变化", err)
		}
		for id, saved := range tracks {
			segments := 4
			if id == kkFOV {
				segments = 1
			}
			times, err := motionTimes(sample.peak, segments, keys)
			if err != nil || len(times) != len(saved) {
				t.Fatal("插键后原时刻丢失", id, err)
			}
			for i, key := range saved {
				if key.Fields["time"] != singleText(times[i]) {
					t.Fatal("时刻不符", id, i)
				}
				if i+1 < len(times) && !sameMotionCurve(key.Curves, motionCurve(times[i], times[i+1], sample.peak)) {
					t.Fatal("原生切线不符", id, i)
				}
			}
		}
	}
	if _, err := motionTimes(.500001, 4, keys); err == nil {
		t.Fatal("未拒绝过近时刻")
	}
}

// Rebuild the camera keys without Studio. The two archived executions used
// the same card and arm/lens curves, with and without position compensation.
func TestKKAIFollowCamera(t *testing.T) {
	root := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集", "11 镜头跟随")
	read := func(name string) []byte {
		t.Helper()
		data, err := os.ReadFile(filepath.Join(root, name))
		if err != nil {
			t.Fatal(err)
		}
		return data
	}
	tracks := func(name string) map[kkTrackID][]kkKey {
		t.Helper()
		app := &App{}
		if _, err := app.SceneAnalyze(filepath.Join(root, name)); err != nil {
			t.Fatal(err)
		}
		ctx := context.Background()
		scene, err := newKKScene(ctx, app.scene.result)
		if err != nil {
			t.Fatal(err)
		}
		data, err := scene.boundTracks(ctx)
		if err != nil {
			t.Fatal(err)
		}
		return data
	}
	var run kkStudio
	for _, line := range bytes.Split(bytes.TrimSpace(read("原卡/observations.jsonl")), []byte("\n")) {
		var row struct{ Event string }
		if err := json.Unmarshal(line, &row); err != nil {
			t.Fatal(err)
		}
		switch row.Event {
		case "pair_rig":
			var rig kkRig
			if err := json.Unmarshal(line, &rig); err != nil {
				t.Fatal(err)
			}
			run.Rigs = append(run.Rigs, rig)
		case "pair_camera":
			if err := json.Unmarshal(line, &run.Camera); err != nil {
				t.Fatal(err)
			}
		}
	}
	if len(run.Rigs) != 2 || run.Camera == nil {
		t.Fatal("缺少镜头或人物基准")
	}
	original := tracks("原卡/pair.png")
	for _, folder := range []string{"重试", "固定机位"} {
		var report struct{ Shot kkShot }
		file := "执行回执.json"
		if folder == "固定机位" {
			file = filepath.Join(folder, file)
		}
		if err := json.Unmarshal(read(file), &report); err != nil {
			t.Fatal(err)
		}
		shot := report.Shot
		times, err := motionTimes(shot.Peak, shot.Segments, original[kkOrigin][:3])
		if err != nil {
			t.Fatal(err)
		}
		weights := make([]float64, len(times))
		for i, v := range times {
			weights[i], _ = motionWeight(v, shot.Peak)
		}
		origins, err := run.followOrigins(shot, weights, original)
		if err != nil {
			t.Fatal(err)
		}
		saved := tracks(filepath.Join(folder, "edited.png"))
		if len(saved[kkOrigin]) != len(times)+1 {
			t.Fatal("平移轨缺键")
		}
		for i, xyz := range origins {
			fields := map[string]string{"time": singleText(times[i])}
			for j, ch := range kkVector {
				fields[ch] = singleText(xyz[j])
			}
			if !sameSingles(fields, saved[kkOrigin][i].Fields) {
				t.Fatal(folder, "平移键偏差", i)
			}
		}
		for _, id := range []kkTrackID{kkOrigin, kkRotation} {
			keys := saved[id]
			if len(keys) < 4 {
				t.Fatal("缺少受保护键")
			}
			for i, k := range original[id] {
				if id == kkOrigin && i < 3 {
					continue
				}
				got := keys[len(keys)-len(original[id])+i]
				if !sameSingles(got.Fields, k.Fields) || !sameMotionCurve(got.Curves, k.Curves) {
					t.Fatal("受保护轨道变化", id, i)
				}
			}
		}
	}
}
