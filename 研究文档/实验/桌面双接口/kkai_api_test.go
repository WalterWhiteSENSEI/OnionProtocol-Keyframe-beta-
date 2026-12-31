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
		Copy kkDraft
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
