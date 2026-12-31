package desktop

import (
	"bytes"
	"context"
	"strings"
	"testing"
)

func TestKKAIKeyCount(t *testing.T) {
	const track = `<interpolable owner="Timeline" id="guideObjectRot" objectIndex="0" guideObjectPath="joint"><metadata/><keyframe time="0" valueX="0" valueY="0" valueZ="0" valueW="1"/><extra><keyframe time="1"/></extra></interpolable>`
	raw := []byte(`<root duration="1">` + strings.Repeat(track, 3) + "</root>")
	var tl SceneTimeline
	if err := tl.readXML(context.Background(), raw, sceneTimelineClues{}); err != nil {
		t.Fatal(err)
	}
	t.Logf("direct keys=3 counted=%d perTrack=%d previewTimes=%d classification=%s", tl.Keyframes, tl.previewTracks[0].Keyframes, len(tl.previewTracks[0].Times), tl.Classification)
	if tl.Keyframes != 3 || tl.CharacterTracks != 0 || tl.GuideTracks != 0 || tl.Classification != "dynamic" {
		t.Error("extra plugin nodes affected key count or classification")
	}
	var filtered bytes.Buffer
	if err := writeSelectedTracks(&filtered, raw, map[int]bool{1: true}); err != nil {
		t.Fatal(err)
	}
	if filtered.String() != `<root duration="1">`+track+"</root>" {
		t.Fatal("lost metadata during selection")
	}
}
