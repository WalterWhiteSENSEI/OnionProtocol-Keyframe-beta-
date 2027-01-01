package desktop

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

const kkRollbackRoot = "22 单侧隔离与双人物回退"

func TestKKAIRollbackReceiptReal(t *testing.T) {
	for _, path := range kkRollbackSamples(t) {
		dir := filepath.Dir(path)
		name := kkRollbackName(path)
		t.Run(name, func(t *testing.T) {
			data, err := os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			card, err := os.ReadFile(filepath.Join(dir, "已有腕轨.png"))
			if err != nil {
				t.Fatal(err)
			}
			hash := kkHash(card)
			got, err := kkRollbackReceipt(bytes.NewReader(data), hash)
			if err != nil {
				t.Fatalf("真实样本被拒绝: %v", err)
			}
			want := kkObject{
				"session":       kkRollbackStartSession(t, data),
				"cardSHA256":    hash,
				"rolledBack":    4,
				"pausedSamples": 30,
			}
			if !reflect.DeepEqual(got, want) {
				t.Fatalf("回执不符: got=%v want=%v", got, want)
			}
		})
	}
}

func TestKKAIRollbackReceiptRejects(t *testing.T) {
	for _, path := range kkRollbackSamples(t) {
		dir := filepath.Dir(path)
		name := kkRollbackName(path)
		t.Run(name, func(t *testing.T) {
			data, err := os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			card, err := os.ReadFile(filepath.Join(dir, "已有腕轨.png"))
			if err != nil {
				t.Fatal(err)
			}
			hash := kkHash(card)
			wrong := []byte(hash)
			wrong[0] = '0'
			if wrong[0] == hash[0] {
				wrong[0] = '1'
			}
			badHash := string(wrong)
			rows := kkRollbackRows(t, data)
			checkRows := func(name string, mutate func([]map[string]any) []map[string]any, hash string) {
				t.Helper()
				var mutated []map[string]any
				if err := json.Unmarshal(mustJSON(t, rows), &mutated); err != nil {
					t.Fatal(err)
				}
				mutated = mutate(mutated)
				var buf bytes.Buffer
				for _, row := range mutated {
					line, err := json.Marshal(row)
					if err != nil {
						t.Fatal(err)
					}
					buf.Write(line)
					buf.WriteByte('\n')
				}
				if _, err := kkRollbackReceipt(&buf, hash); err == nil {
					t.Errorf("%s 被接受", name)
				} else {
					t.Logf("%s: %v", name, err)
				}
			}
			check := func(name string, mutate func([]map[string]any), hash string) {
				t.Helper()
				checkRows(name, func(rows []map[string]any) []map[string]any {
					mutate(rows)
					return rows
				}, hash)
			}
			checkRaw := func(name string, mutated []byte, hash string) {
				t.Helper()
				if _, err := kkRollbackReceipt(bytes.NewReader(mutated), hash); err == nil {
					t.Errorf("%s 被接受", name)
				} else {
					t.Logf("%s: %v", name, err)
				}
			}
			check("错卡", func([]map[string]any) {}, badHash)
			check("保存卡哈希篡改", func(rows []map[string]any) {
				kkRollbackFind(t, rows, "persistence_card", "saved")["sha256"] = badHash
			}, hash)
			check("重载卡哈希篡改", func(rows []map[string]any) {
				kkRollbackFind(t, rows, "persistence_card", "loaded")["sha256"] = badHash
			}, hash)
			check("会话篡改", func(rows []map[string]any) {
				kkRollbackFind(t, rows, "duo_sample", "")["session"] = "00000000000000000000000000000000"
			}, hash)
			check("暂停时刻篡改", func(rows []map[string]any) {
				kkRollbackFind(t, rows, "duo_sample", "")["clock"] = 0.26
			}, hash)
			check("回退轨道数篡改", func(rows []map[string]any) {
				kkRollbackFind(t, rows, "duo_sample", "removing")["tracks"] = 2
			}, hash)
			check("人物实例篡改", func(rows []map[string]any) {
				kkRollbackArmRow(t, kkRollbackFind(t, rows, "duo_sample", ""), "primary")["instance"] = 1
			}, hash)
			check("主轨启用状态篡改", func(rows []map[string]any) {
				kkRollbackArmRow(t, kkRollbackFind(t, rows, "duo_sample", "removing"), "primary")["enabled"] = false
			}, hash)
			check("腕轨键篡改", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "batch_added", "")
				keys := row["keys"].([]any)
				keys[1].(map[string]any)["q"].([]any)[2] = 0.1
			}, hash)
			check("腕轨切线篡改", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "batch_added", "")
				keys := row["keys"].([]any)
				keys[0].(map[string]any)["curve"].([]any)[1].([]any)[0] = 0
			}, hash)
			check("回退阶段篡改", func(rows []map[string]any) {
				kkRollbackFind(t, rows, "duo_sample", "rollback")["stage"] = "next"
			}, hash)
			check("请求绑定篡改", func(rows []map[string]any) {
				kkRollbackFind(t, rows, "register_request", "")["guide"] = 0
			}, hash)
			check("清场残留", func(rows []map[string]any) {
				kkRollbackFind(t, rows, "cleanup", "")["tracks"] = 1
			}, hash)
			check("缺少清场字段", func(rows []map[string]any) {
				delete(kkRollbackFind(t, rows, "cleanup", ""), "empty")
			}, hash)
			check("缺少暂停字段", func(rows []map[string]any) {
				delete(kkRollbackFind(t, rows, "duo_sample", ""), "selected")
			}, hash)
			check("缺少人物字段", func(rows []map[string]any) {
				delete(kkRollbackArmRow(t, kkRollbackFind(t, rows, "duo_sample", ""), "primary"), "root")
			}, hash)
			check("缺少腕轨键字段", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "batch_added", "")
				delete(row["keys"].([]any)[0].(map[string]any), "q")
			}, hash)
			checkRaw("大小写变体会话", kkRollbackCaseTop(t, data, "duo_sample", "", "session", "00000000000000000000000000000000"), hash)
			checkRaw("大小写变体暂停时刻", kkRollbackCaseTop(t, data, "duo_sample", "", "clock", 0.26), hash)
			checkRaw("大小写变体暂停轨道", kkRollbackCaseTop(t, data, "duo_sample", "", "tracks", 3), hash)
			checkRaw("大小写变体清场轨道", kkRollbackCaseTop(t, data, "cleanup", "", "tracks", 1), hash)
			checkRaw("大小写变体人物实例", kkRollbackCaseArm(t, data, "duo_sample", "", "primary", "instance", -777777777), hash)
			checkRaw("大小写变体隐藏回退", kkRollbackHideRollback(t, data), hash)
			check("Unicode折叠会话", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "duo_sample", "")
				old := row["session"]
				row["session"] = "00000000000000000000000000000000"
				row["\u017fession"] = old
			}, hash)
			check("Unicode折叠暂停轨道", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "duo_sample", "")
				old := row["tracks"]
				row["tracks"] = 3
				row["track\u017f"] = old
			}, hash)
			check("Unicode折叠人物实例", func(rows []map[string]any) {
				arm := kkRollbackArmRow(t, kkRollbackFind(t, rows, "duo_sample", ""), "primary")
				old := arm["instance"]
				arm["instance"] = -777777777
				arm["in\u017ftance"] = old
			}, hash)
			checkRaw("重复小写键", kkRollbackDuplicateTop(t, data, "duo_sample", "", "session", "00000000000000000000000000000000"), hash)
			check("四元数多余分量", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "batch_added", "")
				key := row["keys"].([]any)[0].(map[string]any)
				key["q"] = append(key["q"].([]any), 0.5)
			}, hash)
			check("根位置多余分量", func(rows []map[string]any) {
				arm := kkRollbackArmRow(t, kkRollbackFind(t, rows, "duo_sample", ""), "primary")
				arm["root"] = append(arm["root"].([]any), 0.5)
			}, hash)
			check("输入缺少分量", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "duo_sample", "")
				row["input"] = row["input"].([]any)[:2]
			}, hash)
			for _, field := range []string{"target", "rotation"} {
				field := field
				check(field+"多余分量", func(rows []map[string]any) {
					arm := kkRollbackArmRow(t, kkRollbackFind(t, rows, "duo_sample", ""), "primary")
					arm[field] = append(arm[field].([]any), 0.5)
				}, hash)
			}
			check("切线多余行", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "batch_added", "")
				key := row["keys"].([]any)[0].(map[string]any)
				key["curve"] = append(key["curve"].([]any), []any{0, 0, 0, 0})
			}, hash)
			for _, field := range []string{"root", "target", "rotation"} {
				field := field
				check("空"+field+"分量", func(rows []map[string]any) {
					arm := kkRollbackArmRow(t, kkRollbackFind(t, rows, "duo_sample", ""), "primary")
					arm[field].([]any)[0] = nil
				}, hash)
			}
			check("空输入分量", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "duo_sample", "")
				row["input"].([]any)[0] = nil
			}, hash)
			check("空四元数分量", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "batch_added", "")
				row["keys"].([]any)[0].(map[string]any)["q"].([]any)[2] = nil
			}, hash)
			check("空切线分量", func(rows []map[string]any) {
				row := kkRollbackFind(t, rows, "batch_added", "")
				row["keys"].([]any)[0].(map[string]any)["curve"].([]any)[0].([]any)[0] = nil
			}, hash)
			check("缺少build profile", func(rows []map[string]any) {
				delete(rows[0], "profile")
			}, hash)
			check("跨段键符号翻转", func(rows []map[string]any) {
				for _, row := range rows {
					if row["event"] != "duo_sample" || row["mode"] != "reloaded" {
						continue
					}
					for _, role := range []string{"primary", "observer"} {
						arm := row[role].(map[string]any)
						keys, ok := arm["keys"].([]any)
						if !ok {
							continue
						}
						for _, item := range keys {
							q := item.(map[string]any)["q"].([]any)
							for i := range q {
								q[i] = -q[i].(float64)
							}
						}
					}
				}
			}, hash)
			check("判例篡改", func(rows []map[string]any) {
				rows[0]["study"] = "duo-other"
			}, hash)
			check("中间行置空", func(rows []map[string]any) {
				rows[len(rows)/2] = nil
			}, hash)
			checkRaw("缺少完成", kkRollbackDropLast(t, data), hash)
			if _, err := kkRollbackReceipt(bytes.NewReader(data[:len(data)-100]), hash); err == nil {
				t.Error("截断字节被接受")
			} else {
				t.Logf("截断字节: %v", err)
			}
		})
	}
}

func TestKKAIRollbackReceiptBadInput(t *testing.T) {
	samples := kkRollbackSamples(t)
	data, err := os.ReadFile(samples[0])
	if err != nil {
		t.Fatal(err)
	}
	card, err := os.ReadFile(filepath.Join(filepath.Dir(samples[0]), "已有腕轨.png"))
	if err != nil {
		t.Fatal(err)
	}
	hash := kkHash(card)
	if _, err := kkRollbackReceipt(nil, hash); err == nil {
		t.Error("nil reader was accepted")
	}
	if _, err := kkRollbackReceipt(bytes.NewReader(nil), hash); err == nil {
		t.Error("empty receipt was accepted")
	}
	if _, err := kkRollbackReceipt(bytes.NewReader([]byte("{}\n")), hash); err == nil {
		t.Error("incomplete receipt was accepted")
	}
	if _, err := kkRollbackReceipt(bytes.NewReader(data), strings.ToUpper(hash)); err == nil {
		t.Error("non-canonical hash was accepted")
	}
	if _, err := kkRollbackReceipt(bytes.NewReader(data), "not-a-hash"); err == nil {
		t.Error("invalid hash was accepted")
	}
}

func kkRollbackSamples(t *testing.T) []string {
	t.Helper()
	root := filepath.Join("..", "..", "..", "研究文档", "实验数据", "实机采集", kkRollbackRoot, "双人物回退")
	paths, err := filepath.Glob(filepath.Join(root, "*", "*", "腕轨冲突", "observations.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	sort.Strings(paths)
	if len(paths) != 8 {
		t.Fatalf("真实双人物回退样本数为 %d，应为 8", len(paths))
	}
	return paths
}

func kkRollbackName(path string) string {
	preset := filepath.Base(filepath.Dir(filepath.Dir(filepath.Dir(path))))
	profile := filepath.Base(filepath.Dir(filepath.Dir(path)))
	return preset + "-" + profile
}

func kkRollbackStartSession(t *testing.T, data []byte) string {
	t.Helper()
	lines := bytes.Split(data, []byte{'\n'})
	if len(lines) < 2 {
		t.Fatal("缺少 start 事件")
	}
	var start struct {
		Session string `json:"session"`
	}
	if err := json.Unmarshal(lines[1], &start); err != nil || start.Session == "" {
		t.Fatal("start 会话无效", err)
	}
	return start.Session
}

func kkRollbackRows(t *testing.T, data []byte) []map[string]any {
	t.Helper()
	var rows []map[string]any
	for _, line := range bytes.Split(bytes.TrimSpace(data), []byte{'\n'}) {
		var row map[string]any
		if err := json.Unmarshal(line, &row); err != nil {
			t.Fatal(err)
		}
		rows = append(rows, row)
	}
	return rows
}

func kkRollbackFind(t *testing.T, rows []map[string]any, event, stage string) map[string]any {
	t.Helper()
	for _, row := range rows {
		if row["event"] == event && (stage == "" || row["stage"] == stage) {
			return row
		}
	}
	t.Fatalf("缺少 %s/%s", event, stage)
	return nil
}

func kkRollbackArmRow(t *testing.T, row map[string]any, name string) map[string]any {
	t.Helper()
	arm, ok := row[name].(map[string]any)
	if !ok {
		t.Fatalf("%s 不是对象", name)
	}
	return arm
}

func mustJSON(t *testing.T, value any) []byte {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func kkRollbackRawLines(t *testing.T, data []byte) [][]byte {
	t.Helper()
	lines := bytes.Split(bytes.TrimSpace(data), []byte{'\n'})
	out := make([][]byte, len(lines))
	for i, line := range lines {
		out[i] = append([]byte(nil), line...)
	}
	return out
}

func kkRollbackRawJoin(lines [][]byte) []byte {
	return append(bytes.Join(lines, []byte{'\n'}), '\n')
}

func kkRollbackRawFind(t *testing.T, lines [][]byte, event, stage string) int {
	t.Helper()
	for i, line := range lines {
		var row map[string]json.RawMessage
		if err := json.Unmarshal(line, &row); err != nil {
			t.Fatal(err)
		}
		var foundEvent, foundStage string
		if err := json.Unmarshal(row["event"], &foundEvent); err != nil {
			t.Fatal(err)
		}
		if raw, ok := row["stage"]; ok {
			if err := json.Unmarshal(raw, &foundStage); err != nil {
				t.Fatal(err)
			}
		}
		if foundEvent == event && (stage == "" || foundStage == stage) {
			return i
		}
	}
	t.Fatalf("缺少 %s/%s", event, stage)
	return -1
}

func kkRollbackAppendField(t *testing.T, line []byte, key string, value any) []byte {
	t.Helper()
	line = bytes.TrimSpace(line)
	if len(line) == 0 || line[len(line)-1] != '}' {
		t.Fatal("对象结尾无效")
	}
	out := append([]byte(nil), line[:len(line)-1]...)
	out = append(out, ',')
	out = append(out, mustJSON(t, key)...)
	out = append(out, ':')
	out = append(out, mustJSON(t, value)...)
	out = append(out, '}')
	return out
}

func kkRollbackCaseTop(t *testing.T, data []byte, event, stage, field string, invalid any) []byte {
	t.Helper()
	return kkRollbackInjectTop(t, data, event, stage, field, invalid, strings.ToUpper(field[:1])+field[1:])
}

func kkRollbackDuplicateTop(t *testing.T, data []byte, event, stage, field string, invalid any) []byte {
	t.Helper()
	return kkRollbackInjectTop(t, data, event, stage, field, invalid, field)
}

func kkRollbackInjectTop(t *testing.T, data []byte, event, stage, field string, invalid any, injected string) []byte {
	t.Helper()
	lines := kkRollbackRawLines(t, data)
	index := kkRollbackRawFind(t, lines, event, stage)
	var row map[string]json.RawMessage
	if err := json.Unmarshal(lines[index], &row); err != nil {
		t.Fatal(err)
	}
	old, ok := row[field]
	if !ok {
		t.Fatalf("%s 缺少 %s", event, field)
	}
	row[field] = mustJSON(t, invalid)
	line := kkRollbackAppendField(t, mustJSON(t, row), injected, old)
	lines[index] = line
	return kkRollbackRawJoin(lines)
}

func kkRollbackDropLast(t *testing.T, data []byte) []byte {
	t.Helper()
	lines := kkRollbackRawLines(t, data)
	if len(lines) == 0 {
		t.Fatal("空回执")
	}
	return kkRollbackRawJoin(lines[:len(lines)-1])
}

func kkRollbackCaseArm(t *testing.T, data []byte, event, stage, arm, field string, invalid any) []byte {
	t.Helper()
	lines := kkRollbackRawLines(t, data)
	index := kkRollbackRawFind(t, lines, event, stage)
	var row map[string]json.RawMessage
	if err := json.Unmarshal(lines[index], &row); err != nil {
		t.Fatal(err)
	}
	var object map[string]json.RawMessage
	if err := json.Unmarshal(row[arm], &object); err != nil {
		t.Fatal(err)
	}
	old, ok := object[field]
	if !ok {
		t.Fatalf("%s 缺少 %s", arm, field)
	}
	object[field] = mustJSON(t, invalid)
	raw := kkRollbackAppendField(t, mustJSON(t, object), strings.ToUpper(field[:1])+field[1:], old)
	row[arm] = raw
	lines[index] = mustJSON(t, row)
	return kkRollbackRawJoin(lines)
}

func kkRollbackHideRollback(t *testing.T, data []byte) []byte {
	t.Helper()
	lines := kkRollbackRawLines(t, data)
	index := kkRollbackRawFind(t, lines, "duo_sample", "rollback")
	copyLine := kkRollbackAppendField(t, append([]byte(nil), lines[index]...), "Event", "verifier_noise")
	tail := append([][]byte{copyLine}, lines[index+1:]...)
	lines = append(lines[:index+1], tail...)
	return kkRollbackRawJoin(lines)
}
