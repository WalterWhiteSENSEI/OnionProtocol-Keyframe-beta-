package desktop

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

type kkObjects struct {
	Kind   *int32 `json:"kind,omitempty"`
	Offset int    `json:"offset,omitempty"`
	Limit  int    `json:"limit,omitempty"`
}
type kkTracks struct {
	Domain    string `json:"domain,omitempty"`
	Owner     string `json:"owner,omitempty"`
	Model     string `json:"model,omitempty"`
	TreeIndex *int   `json:"treeIndex,omitempty"`
	DraftOnly bool   `json:"draftOnly,omitempty"`
	Offset    int    `json:"offset,omitempty"`
	Limit     int    `json:"limit,omitempty"`
}
type kkKeys struct {
	Track  int `json:"track"`
	Offset int `json:"offset,omitempty"`
	Limit  int `json:"limit,omitempty"`
}

func kkPage(offset, limit int) (int, error) {
	if offset < 0 || limit < 0 || limit > 40 {
		return 0, errors.New("offset 从 0 开始，每次最多 40 条")
	}
	if limit == 0 {
		limit = 10
	}
	return limit, nil
}

func kkRegister[T any](server *mcp.Server, s *kkScene, name, desc string, run func(context.Context, T) (any, error)) {
	tool := &mcp.Tool{Name: name, Description: desc, Annotations: &mcp.ToolAnnotations{ReadOnlyHint: name != "kkai_execute" && name != "kkai_add_wrists"}}
	mcp.AddTool(server, tool, func(ctx context.Context, _ *mcp.CallToolRequest, in T) (*mcp.CallToolResult, any, error) {
		if err := s.current(); err != nil {
			return nil, nil, err
		}
		out, err := run(ctx, in)
		if err != nil {
			return nil, nil, err
		}
		data, err := json.Marshal(out)
		if err != nil {
			return nil, nil, err
		}
		if len(data) > 256<<10 {
			return nil, nil, errors.New("结果过长，请缩小查询或草稿范围")
		}
		return nil, json.RawMessage(data), nil
	})
}

func (s *kkScene) tools() *mcp.Server {
	return s.toolServer(true)
}

func (s *kkScene) toolServer(allowStudio bool) *mcp.Server {
	// The tool set is fixed before Connect. An initial list-changed timer
	// can otherwise attempt to notify a short-lived session after stdin EOF.
	options := &mcp.ServerOptions{Capabilities: &mcp.ServerCapabilities{
		Logging: &mcp.LoggingCapabilities{},
		Tools:   &mcp.ToolCapabilities{ListChanged: false},
	}}
	server := mcp.NewServer(&mcp.Implementation{Name: "kkai-scene", Version: "0.1.0"}, options)
	kkRegister(server, s, "kkai_scene", "查看当前离线场景卡、各领域轨道和可尝试起草的轨数。所有编号从零开始。", func(_ context.Context, _ struct{}) (any, error) {
		return s.summary(), nil
	})
	kkRegister(server, s, "kkai_environment", "查看当前相机及十个槽位、地图变换、角色光和地图光。单位与坐标均按原卡。", func(_ context.Context, _ struct{}) (any, error) {
		return s.environment()
	})
	kkRegister(server, s, "kkai_objects", "查询对象树与原卡变换。kind 可选 0 人物、1 道具、2 灯、3 文件夹、4 路径、5 相机、7 文本。offset 为起始 treeIndex，limit 默认 10，最多 40。", func(_ context.Context, in kkObjects) (any, error) {
		limit, err := kkPage(in.Offset, in.Limit)
		if err != nil {
			return nil, err
		}
		rows := []kkObject{}
		for i := in.Offset; i < len(s.info.Objects); i++ {
			n := s.info.Objects[i]
			if in.Kind != nil && n.ObjectType != *in.Kind {
				continue
			}
			if len(rows) == limit {
				return kkObject{"objects": rows, "nextOffset": i}, nil
			}
			rows = append(rows, s.object(i))
		}
		return kkObject{"objects": rows}, nil
	})
	kkRegister(server, s, "kkai_tracks", "按 domain (character/camera/scene/light/material/other)、owner、model、treeIndex 筛选。draftOnly 仅看可起草的轨。offset 为起始轨号，limit 最大 40。", func(_ context.Context, in kkTracks) (any, error) {
		limit, err := kkPage(in.Offset, in.Limit)
		if err != nil {
			return nil, err
		}
		rows := []kkTrack{}
		for i := in.Offset; i < len(s.tracks); i++ {
			t := s.tracks[i]
			if in.Domain != "" && t.Domain != in.Domain || in.Owner != "" && t.Owner != in.Owner || in.Model != "" && t.Model != in.Model {
				continue
			}
			if in.TreeIndex != nil && (t.Target == nil || *t.Target != *in.TreeIndex) {
				continue
			}
			if in.DraftOnly && t.Reason != "" {
				continue
			}
			if len(rows) == limit {
				return kkObject{"tracks": rows, "nextOffset": i}, nil
			}
			rows = append(rows, t)
		}
		return kkObject{"tracks": rows}, nil
	})
	kkRegister(server, s, "kkai_keys", "读取原始键、时间和曲线，按 XML 顺序分页。offset 为起始键号，limit 最大 40。channels 给出提案的值顺序。", func(ctx context.Context, in kkKeys) (any, error) {
		limit, err := kkPage(in.Offset, in.Limit)
		if err != nil {
			return nil, err
		}
		t, err := s.track(in.Track)
		if err != nil {
			return nil, err
		}
		keys, err := s.keys(ctx, t, in.Offset, limit)
		if err != nil {
			return nil, err
		}
		result := kkObject{"target": t, "keys": keys}
		if in.Offset < t.Keys-len(keys) {
			result["nextOffset"] = in.Offset + len(keys)
		}
		return result, nil
	})
	kkRegister(server, s, "kkai_preflight", "只读预检一批新增人物旋转轨。targets 每项用人物 dictKey 和完整 guideObjectPath。canAddAll 要求全批路径可用且无原轨。includeRollback 可选，读取本卡已配置的历史回退记录，和当前请求分开报告。", func(_ context.Context, in kkPreflight) (any, error) {
		return s.preflight(in)
	})
	kkRegister(server, s, "kkai_layout", "规划已存在道具的同父级移动 move 或复制 copy。使用 treeIndex 和原卡语义的三维 position、rotation、scale。仅返回 JSON 布局提案。", func(_ context.Context, in kkLayout) (any, error) {
		return s.layout(in)
	})
	kkRegister(server, s, "kkai_draft", "从原始 XML 独立生成整批草稿。先查键，按 channels 次序传完整 values，旋转填 xyzw 单位四元数，开关填 0 或 1。最多 64 键。返回前后值及校验摘要，仅在内存中复读。", func(ctx context.Context, in kkProposal) (any, error) {
		draft, _, err := s.draft(ctx, in)
		return draft, err
	})
	kkRegister(server, s, "kkai_fullbody", "只读全身草稿。pose 必须是 13 个实测 IK 世界 XYZ，顺序为髋、左肩肘腕、右肩肘腕、左髋膝踝、右髋膝踝。left/right 为相对各自初始肩的世界向量（单位臂长），turn ±60 度，drop 0 至 0.4 倍腿长。返回 13 轨各 5 键世界增量及残差，不写卡。", kkSolveFullBody)
	if allowStudio {
		s.registerStudio(server)
	}
	return server
}

// Each stdio process receives a single user-selected scene at startup.
// Tool arguments have no file path or network endpoint field.
func RunKKAIMCP(ctx context.Context, path string) error {
	s, err := kkLoadScene(ctx, path)
	if err != nil {
		return err
	}
	return s.tools().Run(ctx, &mcp.StdioTransport{})
}

func kkLoadScene(ctx context.Context, path string) (*kkScene, error) {
	app := &App{}
	view, err := app.SceneAnalyze(path)
	if err != nil {
		return nil, fmt.Errorf("读取场景卡失败：%w", err)
	}
	info, err := app.sceneResult(view.ID)
	if err != nil {
		return nil, err
	}
	return newKKScene(ctx, info)
}
