package desktop

import (
	"context"
	"crypto/subtle"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// One immutable scene per process. HTTP never registers Studio writers,
// even when the parent process has configured a Studio experiment.
func RunKKAIHTTP(ctx context.Context, path string, port uint16) error {
	token := os.Getenv("KKAI_MCP_TOKEN")
	if len(token) < 32 || strings.IndexFunc(token, func(r rune) bool { return r < 33 || r > 126 }) >= 0 {
		return errors.New("请设置 KKAI_MCP_TOKEN（至少 32 位可打印 ASCII，不能含空白）")
	}
	scene, err := kkLoadScene(ctx, path)
	if err != nil {
		return err
	}
	listener, err := net.Listen("tcp4", fmt.Sprintf("127.0.0.1:%d", port))
	if err != nil {
		return err
	}
	defer listener.Close()
	host := listener.Addr().String()
	tools := scene.toolServer(false)
	handler := mcp.NewStreamableHTTPHandler(func(*http.Request) *mcp.Server { return tools }, &mcp.StreamableHTTPOptions{Stateless: true, JSONResponse: true})
	gate := make(chan struct{}, 8)
	srv := &http.Server{
		BaseContext:       func(net.Listener) context.Context { return ctx },
		ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 15 * time.Second, WriteTimeout: 45 * time.Second, IdleTimeout: 60 * time.Second,
		Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Cache-Control", "no-store")
			if r.Host != host || len(r.Header.Values("Origin")) != 0 {
				http.Error(w, "forbidden", 403)
				return
			}
			if len(r.Header.Values("Authorization")) != 1 || subtle.ConstantTimeCompare([]byte(r.Header.Get("Authorization")), []byte("Bearer "+token)) != 1 {
				w.Header().Set("WWW-Authenticate", "Bearer")
				http.Error(w, "unauthorized", 401)
				return
			}
			if r.URL.Path != "/mcp" {
				http.NotFound(w, r)
				return
			}
			select {
			case gate <- struct{}{}:
				defer func() { <-gate }()
			default:
				http.Error(w, "busy", 429)
				return
			}
			r.Body = http.MaxBytesReader(w, r.Body, 1<<20)
			req, cancel := context.WithTimeout(r.Context(), 30*time.Second)
			defer cancel()
			handler.ServeHTTP(w, r.WithContext(req))
		}),
	}
	stop := context.AfterFunc(ctx, func() { _ = srv.Close() })
	defer stop()
	if err = json.NewEncoder(os.Stdout).Encode(kkObject{"endpoint": "http://" + host + "/mcp", "readOnly": true}); err != nil {
		return err
	}
	err = srv.Serve(listener)
	if errors.Is(err, http.ErrServerClosed) {
		return nil
	}
	return err
}
