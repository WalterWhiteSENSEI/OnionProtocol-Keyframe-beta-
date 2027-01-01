package desktop

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

// Replay the production reader against the probe's raw logs, including both
// forms of "selected" and the cancelled two-track rollback in reverse order.
func TestKKAIWristReceipt(t *testing.T) {
	ctx := context.Background()
	base := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集")
	source := filepath.Join(base, "22 单侧隔离与双人物回退", "双人物回退", "女预设", "精简", "腕轨冲突", "已有腕轨.png")
	app := &App{}
	if _, err := app.SceneAnalyze(source); err != nil {
		t.Fatal(err)
	}
	scene, err := newKKScene(ctx, app.scene.result)
	if err != nil {
		t.Fatal(err)
	}
	read := func(path string) []byte {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		return data
	}
	root := filepath.Join(base, "24 桌面新增腕轨", "女预设")
	var report struct {
		Jobs map[string]struct {
			Request kkWristRequest
			Receipt struct{ Batch, Status string }
		}
	}
	if err := json.Unmarshal(read(filepath.Join(root, "执行回执.json")), &report); err != nil {
		t.Fatal(err)
	}
	folders := map[string]string{"copy": "外部调用", "pair": "内置调用", "conflict": "已有轨冲突", "cancel": "中途取消", "retry": "取消后重试"}
	for id, label := range folders {
		t.Run(id, func(t *testing.T) {
			job := report.Jobs[id]
			dst := filepath.Join(t.TempDir(), job.Receipt.Batch, "rebind")
			if err := os.MkdirAll(dst, 0700); err != nil {
				t.Fatal(err)
			}
			write := func(name string, data []byte) {
				if err := os.WriteFile(filepath.Join(dst, name), data, 0600); err != nil {
					t.Fatal(err)
				}
			}
			dir := filepath.Join(root, label)
			raw := read(filepath.Join(dir, "observations.jsonl"))
			var build kkWristEvent
			if err := json.Unmarshal(bytes.SplitN(raw, []byte("\n"), 2)[0], &build); err != nil {
				t.Fatal(err)
			}
			run := kkStudio{PID: build.PID, Assembly: build.Assembly, WristSource: kkHash(read(source))}
			draft, available, err := scene.wristDraft(job.Request)
			if err != nil {
				t.Fatal(err)
			}
			replay := func(data []byte) (kkObject, error) {
				write("observations.jsonl", data)
				return run.wristReceipt(ctx, scene, job.Request, dst, kkHash(draft), available)
			}
			if job.Receipt.Status == "saved" {
				write("edited.png", read(filepath.Join(dir, "edited.png")))
			}
			if id == "cancel" {
				write("cancel", nil)
			}
			result, err := replay(raw)
			if err != nil || result["status"] != job.Receipt.Status {
				t.Fatalf("回执不匹配 %v %v", result, err)
			}
			lines := bytes.Split(bytes.TrimSpace(raw), []byte("\n"))
			if _, err := replay(bytes.Join(lines[:len(lines)-1], []byte("\n"))); err == nil {
				t.Fatal("接受缺少结束事件的日志")
			}
			if id != "cancel" {
				return
			}
			for i, line := range lines {
				var event kkWristEvent
				if err := json.Unmarshal(line, &event); err != nil {
					t.Fatal(err)
				}
				switch event.Event {
				case "wrist_removing":
					*event.Hash += 1
				case "wrist_result":
					event.Hands[0].Bone = []float64{1, 0, 0, 0}
				default:
					continue
				}
				lines[i], err = json.Marshal(event)
				if err != nil {
					t.Fatal(err)
				}
				if _, err := replay(bytes.Join(lines, []byte("\n"))); err == nil {
					t.Fatalf("接受损坏的 %s", event.Event)
				}
				lines[i] = line
			}
		})
	}
}

// Resolve the old left wrist by dictionary key even when its track is muted.
// A prepared run must stop matching if the selected PNG changes in place.
func TestKKAIWristDraftCards(t *testing.T) {
	for _, sample := range kkRollbackSamples(t) {
		t.Run(kkRollbackName(sample), func(t *testing.T) {
			dir := t.TempDir()
			write := func(name string, data []byte) {
				if err := os.WriteFile(filepath.Join(dir, name), data, 0600); err != nil {
					t.Fatal(err)
				}
			}
			data, err := os.ReadFile(filepath.Join(filepath.Dir(sample), "已有腕轨.png"))
			if err != nil {
				t.Fatal(err)
			}
			write("ready", []byte("1"))
			write("card.png", data)
			app := &App{}
			if _, err := app.SceneAnalyze(filepath.Join(dir, "card.png")); err != nil {
				t.Fatal(err)
			}
			scene, err := newKKScene(context.Background(), app.scene.result)
			if err != nil {
				t.Fatal(err)
			}
			run := kkStudio{PID: 1, dir: filepath.Join(dir, "run"), WristSource: kkHash(data)}
			if _, err := run.source(scene); err != nil {
				t.Fatal(err)
			}
			for i, track := range scene.tracks {
				person := scene.info.Objects[*track.Target].DictionaryKey
				in := kkWristRequest{ID: "sample", Targets: []kkWristTarget{
					{Person: person, Path: "cf_t_hand_R(work)", Degrees: 8},
					{Person: person, Path: "cf_t_hand_L(work)", Degrees: -6},
				}}
				first, free, err := scene.wristDraft(in)
				if err != nil || free != 1 {
					t.Fatalf("原轨检查失败 %d %v", free, err)
				}
				scene.tracks[i].Enabled = false
				second, free, err := scene.wristDraft(in)
				if err != nil || free != 1 || !bytes.Equal(first, second) {
					t.Fatalf("禁用后原轨保护变化 %d %v", free, err)
				}
			}
			data[len(data)-1] ^= 1
			write("card.png", data)
			if _, err := run.source(scene); err == nil {
				t.Fatal("换卡后仍能执行")
			}
		})
	}
}
