package desktop

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"encoding/xml"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

type auditScene struct {
	Code, PathHash, Version, Status, TreeError string
	Size                                       int64
	AboveDesktopLimit                          bool
	Objects, Characters                        int
	Offset, Length                             int64
	XMLHash                                    string
	Tracks, Keys, ExportTrack                  int
	FullEqual, TrackEqual                      bool
	Bindings                                   []auditTarget
}
type auditTarget struct {
	Index              *int
	Kind, DictKey      int32
	FK, IK             bool
	ActiveFK, ActiveIK []bool
	Preview, Keys      int
	Disabled           bool
}

func scanKeys(t *testing.T, path string, out *auditScene, scratch string) string {
	ctx := context.Background()
	input, err := shareSingleFile(path)
	if err != nil {
		return "input_error"
	}
	f, err := input.open()
	if err != nil {
		return "open_error"
	}
	defer f.Close()
	size := input.info.Size()
	out.Size = size
	out.AboveDesktopLimit = size > sceneFileLimit
	if size > 2<<30 {
		return "above_research_limit"
	}
	// Read only PNG chunks within the desktop limit. Use the actual file
	// length for random access to the appended data in this research probe.
	png, start, _ := scenePNGRange(f, min(size, sceneFileLimit))
	if !png || start <= 0 {
		return "png_unresolved"
	}
	if start == size {
		return "png_only"
	}
	p := io.NewSectionReader(f, start, size-start)
	card := &sceneAnalysis{input: input, PNGSize: start}
	if readSceneHeader(ctx, p, card) != "" {
		return "header_unresolved"
	}
	out.Version = card.Version
	plugins, indexed := shareSceneKKEx(ctx, p)
	if !indexed {
		fallback, err := inspectSceneTimeline(ctx, p, 0, nil)
		if err == nil && !fallback.Present && fallback.ParseError == "" {
			return "no_index_no_timeline_detected"
		}
		return "kkex_unresolved"
	}
	if plugins.timeline == nil {
		return "no_timeline_plugin"
	}
	span := plugins.timeline
	data, err := shareSceneRead(p, span[0], span[1])
	if err != nil {
		return "span_error"
	}
	raw, err := sceneInfoXML(data)
	if err != nil {
		return "sceneInfo_unresolved"
	}
	if len(raw) > shareTimelineMax {
		return "above_xml_limit"
	}
	tl := defaultSceneTimeline(0)
	if err = tl.readXML(ctx, raw, sceneTimelineClues{}); err != nil {
		return "xml_unresolved"
	}
	if !tl.Present {
		// An empty plugin root may contain only clock settings.
		var root struct {
			XMLName  xml.Name   `xml:"root"`
			Duration string     `xml:"duration,attr"`
			Children []struct{} `xml:",any"`
		}
		if xml.Unmarshal(raw, &root) != nil || root.Duration == "" || len(root.Children) != 0 {
			return "xml_unresolved"
		}
	}
	tl.xmlOffset = span[0] + int64(bytes.Index(data, raw))
	tl.xmlSize = int64(len(raw))
	tl.xmlHash = sha256.Sum256(raw)
	out.Offset = start + tl.xmlOffset
	out.Length = tl.xmlSize
	out.XMLHash = fmt.Sprintf("%x", tl.xmlHash)
	out.Tracks = tl.Tracks
	out.Keys = tl.Keyframes
	if tl.Tracks == 0 {
		return "empty_timeline"
	}
	if len(tl.previewTracks) != tl.Tracks {
		return "track_limit"
	}
	objects, _, reason := readFullSceneTree(ctx, p, nil)
	out.TreeError = reason
	if reason == "" {
		tl.bindObjects(objects)
		out.Objects = len(objects)
		for _, node := range objects {
			if node.ObjectType == 0 {
				out.Characters++
			}
		}
	}
	card.Timeline = tl
	for i, row := range tl.previewTracks {
		if row.Keyframes > tl.previewTracks[out.ExportTrack].Keyframes {
			out.ExportTrack = i
		}
		binding := auditTarget{Index: row.Target, Kind: -1, DictKey: -1, Keys: row.Keyframes, Preview: len(row.Times), Disabled: row.Disabled}
		if row.Target != nil {
			obj := objects[*row.Target]
			binding.Kind = obj.ObjectType
			binding.DictKey = obj.DictionaryKey
			if obj.ObjectType == 0 {
				c := obj.Fields["character"].(map[string]any)
				binding.FK = c["enable_fk"].(bool)
				binding.IK = c["enable_ik"].(bool)
				binding.ActiveFK = c["active_fk"].([]bool)
				binding.ActiveIK = c["active_ik"].([]bool)
			}
		}
		out.Bindings = append(out.Bindings, binding)
	}
	if err := checkSceneInput(input, f); err != nil {
		return "input_changed"
	}
	// Normal backend export to Go's isolated test directory, cleaned by testing.
	tmp := filepath.Join(scratch, out.Code+".xml")
	if err := exportSceneTimeline(card, tmp, nil); err != nil {
		t.Errorf("%s full export: %v", out.Code, err)
		return "export_error"
	}
	restored, err := os.ReadFile(tmp)
	out.FullEqual = err == nil && bytes.Equal(raw, restored)
	if err := exportSceneTimeline(card, tmp, map[int]bool{out.ExportTrack: true}); err != nil {
		t.Errorf("%s selection: %v", out.Code, err)
		return "selection_error"
	}
	selected, err := os.ReadFile(tmp)
	if err != nil {
		return "selection_read_error"
	}
	// Compare raw interpolable slices, including parameter attributes and curves.
	before := auditTrackXML(t, raw, out.ExportTrack)
	after := auditTrackXML(t, selected, 0)
	var reduced SceneTimeline
	err = reduced.readXML(ctx, selected, sceneTimelineClues{})
	out.TrackEqual = err == nil && reduced.Tracks == 1 && len(before) > 0 && bytes.Equal(before, after)
	if !out.FullEqual || !out.TrackEqual {
		t.Errorf("%s export changed XML", out.Code)
	}
	return "tracks"
}

func auditTrackXML(t *testing.T, raw []byte, which int) []byte {
	d := xml.NewDecoder(bytes.NewReader(raw))
	for {
		begin := d.InputOffset()
		node, err := d.Token()
		if err == io.EOF {
			return nil
		}
		if err != nil {
			t.Fatal(err)
		}
		if part, ok := node.(xml.StartElement); ok && part.Name.Local == "interpolable" {
			if err := d.Skip(); err != nil {
				t.Fatal(err)
			}
			if which == 0 {
				return raw[begin:d.InputOffset()]
			}
			which--
		}
	}
}

func TestKKAIStudy(t *testing.T) {
	root := os.Getenv("KKAI_STUDIO_SCENES")
	output := os.Getenv("KKAI_RESULTS")
	if root == "" || output == "" {
		t.Skip("set KKAI_STUDIO_SCENES and KKAI_RESULTS")
	}
	type entry struct {
		path, rel string
		size      int64
	}
	var rows []entry
	err := filepath.WalkDir(root, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.Type().IsRegular() && strings.EqualFold(filepath.Ext(path), ".png") {
			info, err := d.Info()
			if err != nil {
				return err
			}
			rel, err := filepath.Rel(root, path)
			if err != nil {
				return err
			}
			rows = append(rows, entry{path, filepath.ToSlash(rel), info.Size()})
		}
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	slices.SortStableFunc(rows, func(a, b entry) int {
		nestedA, nestedB := strings.Contains(a.rel, "/"), strings.Contains(b.rel, "/")
		if nestedA != nestedB {
			if nestedA {
				return 1
			}
			return -1
		}
		if a.size < b.size {
			return -1
		}
		if a.size > b.size {
			return 1
		}
		return 0
	})
	tempDir := t.TempDir()
	var result []auditScene
	for i, file := range rows {
		row := auditScene{Code: fmt.Sprintf("S%02d", i+1), PathHash: fmt.Sprintf("%x", sha256.Sum256([]byte(file.rel)))}
		row.Status = scanKeys(t, file.path, &row, tempDir)
		t.Logf("%s %s v=%s objects=%d tracks=%d keys=%d bytes=%d tree=%s", row.Code, row.Status, row.Version, row.Objects, row.Tracks, row.Keys, row.Length, row.TreeError)
		result = append(result, row)
	}
	packed, err := json.Marshal(result)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(output, "scene-index.json"), packed, 0600); err != nil {
		t.Fatal(err)
	}
}

// Exercise the unmodified desktop entry point for the warning case and the
// real seven-track bridge, including character discovery and KKEx selection.
func TestKKAIRealDesktop(t *testing.T) {
	root := os.Getenv("KKAI_STUDIO_SCENES")
	output := os.Getenv("KKAI_RESULTS")
	if root == "" || output == "" {
		t.Skip("requires local survey")
	}
	var entries []auditScene
	data, err := os.ReadFile(filepath.Join(output, "scene-index.json"))
	if err != nil {
		t.Fatal(err)
	}
	if err = json.Unmarshal(data, &entries); err != nil {
		t.Fatal(err)
	}
	targets := map[string]auditScene{}
	for _, scene := range entries {
		if scene.Code == "S20" || scene.Code == "S34" {
			targets[scene.PathHash] = scene
		}
	}
	if len(targets) != 2 {
		t.Fatal("missing survey cases")
	}
	err = filepath.WalkDir(root, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if !d.Type().IsRegular() {
			return nil
		}
		rel, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		hash := fmt.Sprintf("%x", sha256.Sum256([]byte(filepath.ToSlash(rel))))
		expected, ok := targets[hash]
		if !ok {
			return nil
		}
		app := &App{}
		view, err := app.SceneAnalyze(path)
		if err != nil {
			return err
		}
		info := app.scene.result
		tl := info.Timeline
		if fmt.Sprintf("%x", tl.xmlHash) != expected.XMLHash || tl.Keyframes != expected.Keys ||
			tl.Tracks != expected.Tracks || len(info.Objects) != expected.Objects {
			t.Fatal("desktop mismatch", expected.Code)
		}
		preview := view.Details.TimelineTracks
		for i, tr := range preview {
			if tr.Keyframes != expected.Bindings[i].Keys || len(tr.Times) != expected.Bindings[i].Preview ||
				tr.Disabled != expected.Bindings[i].Disabled || !sameTarget(tr.Target, expected.Bindings[i].Index) {
				t.Fatalf("%s binding or preview mismatch for track %d", expected.Code, i)
			}
		}
		if expected.Code == "S20" {
			count := 0
			for _, tm := range preview[0].Times {
				if tm <= tl.Duration {
					count++
				}
			}
			if len(preview[0].Times) != 120 || count != 43 {
				t.Fatal("S20 data changed")
			}
			t.Logf("S20 first track %d times, %d within %.1f seconds", len(preview[0].Times), count, tl.Duration)
		} else {
			tmp := filepath.Join(t.TempDir(), "trace.xml")
			selected := map[int]bool{48: true, 52: true, 53: true, 54: true, 55: true, 57: true, 58: true}
			if err = exportSceneTimeline(info, tmp, selected); err != nil {
				return err
			}
			picked, err := os.ReadFile(tmp)
			if err != nil {
				return err
			}
			original, err := os.Open(path)
			if err != nil {
				return err
			}
			raw, err := io.ReadAll(io.NewSectionReader(original, expected.Offset, expected.Length))
			original.Close()
			if err != nil {
				return err
			}
			var extracted SceneTimeline
			if err = extracted.readXML(context.Background(), picked, sceneTimelineClues{}); err != nil {
				return err
			}
			if extracted.Tracks != 7 || extracted.Keyframes != 658 {
				t.Fatal("missing selected keys")
			}
			at := 0
			for i := range preview {
				if !selected[i] {
					continue
				}
				if preview[i].Target == nil || *preview[i].Target != 8 || !bytes.Equal(auditTrackXML(t, raw, i), auditTrackXML(t, picked, at)) {
					t.Fatalf("wrong selected track %d", i)
				}
				at++
			}
			t.Logf("S34 %d tracks %d keys, exact source slices, target 8, selected sha256 %x", at, extracted.Keyframes, sha256.Sum256(picked))
		}
		delete(targets, hash)
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	if len(targets) != 0 {
		t.Fatal("missing local card")
	}
}

func sameTarget(a, b *int) bool {
	return a == b || (a != nil && b != nil && *a == *b)
}
