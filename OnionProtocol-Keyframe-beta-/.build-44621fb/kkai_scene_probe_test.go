package desktop

import (
    "bytes"
    "context"
    "encoding/xml"
    "io"
    "math"
    "strings"
    "strconv"
    "os"
    "path/filepath"
    "sort"
    "testing"
)

func TestKKAIReadOnlySample(t *testing.T) {
    directory := os.Getenv("KKAI_STUDIO_SCENES")
    entries, err := os.ReadDir(directory)
    if err != nil { t.Fatal(err) }
    var samples []os.FileInfo
    for _, entry := range entries {
        if entry.Type().IsRegular() && filepath.Ext(entry.Name())==".png" {
            st, err := entry.Info()
            if err==nil && st.Size()<64<<20 { samples=append(samples,st) }
        }
    }
    sort.SliceStable(samples,func(i,j int)bool{return samples[i].Size()<samples[j].Size()})
    timelineCount:=0
    for i,sample:=range samples {
        if i!=13 {continue}
        card,err:=inspectScene(context.Background(),filepath.Join(directory,sample.Name()),func(int,string){})
        if err!=nil {t.Logf("S%02d read failed",i+1);continue}
        tl:=card.Timeline
        targets,refs:=0,0
        for _,row:=range tl.previewTracks {
            if row.Target!=nil {targets++}
            if row.Reference!=nil {refs++}
        }
        t.Logf("S%02d version=%s tree+environment=%t objects=%d embedded=%d class=%s tracks=%d keys=%d linked=%d/%d", i+1,card.Version,card.Environment.ParseError=="",len(card.Objects),card.EmbeddedCharacterCount,tl.Classification,tl.Tracks,tl.Keyframes,targets,refs)
        for n,node:=range card.Objects {
            if node.ObjectType!=0 {continue}
            c:=node.Fields["character"].(map[string]any)
            fk:=c["bones"].(map[string]any)
            ik:=c["ik_targets"].(map[string]any)
            var scaled,denorm,armIDs,innerIDs int
            for id,raw:=range fk {
                b:=raw.(map[string]any)
                changes:=b["changeAmount"].(map[string]any)
                scale:=changes["scale"].(map[string]float64)
                pos:=changes["position"].(map[string]float64)
                if scale["x"]==1 && scale["y"]==1 && scale["z"]==1 {scaled++}
                if pos["x"]!=0 && math.Abs(pos["x"])<1e-35 {denorm++}
                if id=="15" || id=="16" || id=="17" {armIDs++}
                key:=b["dicKey"].(int32)
                if key>=15 && key<=17 {innerIDs++}
            }
            t.Logf("    object=%d FK=%v IK=%v bones=%d targets=%d scale111=%d tinyX=%d IDs15-17=outer%d/inner%d",n,c["enable_fk"],c["enable_ik"],len(fk),len(ik),scaled,denorm,armIDs,innerIDs)
        }
        if tl.xmlSize==0 || tl.xmlSize>32<<20 {continue}
        timelineCount++
        f,err:=card.input.open()
        if err!=nil {t.Fatal("Could not reopen")}
        raw,err:=io.ReadAll(io.NewSectionReader(f,card.PNGSize+tl.xmlOffset,tl.xmlSize))
        f.Close()
        if err!=nil {t.Fatal(err)}
        dec:=xml.NewDecoder(bytes.NewReader(raw))
        actualKeys,curves,guideRot,tracks,rotCurves,rotKeys:=0,0,0,0,0,0
        inRot:=false
        var attrKeys,curveAttrs []string
        characterTracks,armTracks,xyzwCount,unityNorm:=0,0,0,0
        selected:=map[int]bool{}
        for {
            token,err:=dec.Token()
            if err==io.EOF {break}
            if err!=nil {t.Fatal(err)}
            entry,ok:=token.(xml.StartElement)
            if !ok {continue}
            switch entry.Name.Local {
            case "interpolable":
                tracks++
                inRot=false
                for _,a:=range entry.Attr {
                    if a.Name.Local=="id" && a.Value=="guideObjectRot" {guideRot++;inRot=true}
                }
                if inRot {
                    tr:=tl.previewTracks[tracks-1]
                    if tr.Target!=nil && card.Objects[*tr.Target].ObjectType==0 {
                        characterTracks++
                        for _,name:=range []string{"cf_j_arm00_R","cf_j_forearm01_R","cf_j_hand_R"}{
                            if tr.Path==name || strings.HasSuffix(tr.Path,"/"+name) {
                                armTracks++
                                selected[tracks-1]=true
                                t.Logf("    match=%s keys=%d preview=%d disabled=%v FK=%v IK=%v",name,tr.Keyframes,len(tr.Times),tr.Disabled,card.Objects[*tr.Target].Fields["character"].(map[string]any)["enable_fk"],card.Objects[*tr.Target].Fields["character"].(map[string]any)["enable_ik"])
                            }
                        }
                    }
                }
            case "keyframe":
                actualKeys++
                if inRot {
                    rotKeys++
                    ss,fields:=0.0,0
                    for _,a:=range entry.Attr {
                        if rotKeys==1 {attrKeys=append(attrKeys,a.Name.Local)}
                        switch strings.ToLower(a.Name.Local) {
                        case "valuex","valuey","valuez","valuew":
                            if v,err:=strconv.ParseFloat(a.Value,64);err==nil {fields++;ss+=v*v}
                        }
                    }
                    if fields==4 {
                        xyzwCount++
                        if math.Abs(ss-1)<0.0001 {unityNorm++}
                    }
                }
            case "curveKeyframe":
                curves++
                if inRot {
                    rotCurves++
                    if rotCurves==1 {for _,a:=range entry.Attr {curveAttrs=append(curveAttrs,a.Name.Local)}}
                }
            }
        }
        t.Logf("    schema=%v curves=%v characterRotObjects=%d armPaths=%d xyzw=%d normalized=%d",attrKeys,curveAttrs,characterTracks,armTracks,xyzwCount,unityNorm)
        if len(selected)>0 {
            var out bytes.Buffer
            if err:=writeSelectedTracks(&out,raw,selected);err!=nil {t.Fatal(err)}
            t.Logf("    selectedTracks=%d keys=%d curves=%d",len(selected),bytes.Count(out.Bytes(),[]byte("<keyframe ")),bytes.Count(out.Bytes(),[]byte("<curveKeyframe ")))
        }
        t.Logf("    XML tracks=%d keys=%d curveKeys=%d guideObjectRot=%d rotKeys=%d rotCurves=%d",tracks,actualKeys,curves,guideRot,rotKeys,rotCurves)
    }
}
