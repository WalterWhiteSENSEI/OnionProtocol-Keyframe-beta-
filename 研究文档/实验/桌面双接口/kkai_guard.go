package desktop

// trackConflicts returns the slice indices of the guideObjectRot tracks that
// target the character with the given dictionary key through the given guide
// object path.
//
// person is a character dictionary key (sceneObject.DictionaryKey), as used
// by kkTrackID.person. It is neither a treeIndex nor a display name. The
// lookup is intentionally minimal: model, guide object path and the target
// object's dictionary key are the only conditions. Disabled or blocked
// tracks are still reported, because callers use the full set to diagnose
// binding conflicts. Tracks are returned in their original s.tracks order,
// including duplicates; the result is always a non-nil slice.
func (s *kkScene) trackConflicts(person int32, path string) []int {
	conflicts := []int{}
	if s == nil || s.info == nil || path == "" {
		return conflicts
	}
	for i, t := range s.tracks {
		if t.Model != "guideObjectRot" || t.Parameters["guideObjectPath"] != path || t.Target == nil {
			continue
		}
		target := *t.Target
		if target < 0 || target >= len(s.info.Objects) {
			continue
		}
		if s.info.Objects[target].DictionaryKey == person {
			conflicts = append(conflicts, i)
		}
	}
	return conflicts
}
