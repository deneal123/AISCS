// Search a bounded set of neighbouring native-EM points. A returned point is
// accepted only after the server screened it against the complete SWC index.
const keys = ['source_um', 'return_um', 'electrode_um', 'reference_um'];
const distance = (a, b) => Math.hypot(...a.map((v, i) => v - b[i]));
// A dense neuropil can block a whole 100 um neighbourhood (and the source
// contact is often the blocked one), so keep widening the search while the
// operator still has a counter to stop preparation.
const DISTANCES = [10, 25, 50, 100, 200, 400];

function blockedIndices(report, count) {
  if (!Array.isArray(report?.potential_intersections)) throw new Error('invalid_contact_screen');
  const blocked = new Set();
  for (const row of report.potential_intersections) {
    if (!Array.isArray(row?.contact_indices) || !row.contact_indices.length
        || row.contact_indices.some(i => !Number.isInteger(i) || i < 0 || i >= count)) throw new Error('invalid_contact_screen');
    row.contact_indices.forEach(i => blocked.add(i));
  }
  return blocked;
}

// The point-field solver also rejects (a) intersecting source/return exclusion
// spheres, (b) an observation point inside the source/return clearance sphere.
// Screening against morphology alone does not test those relationships, so the
// chosen combination must pass them before it is sent back.
function compatible(pick, index, clearance) {
  if (index === 1 && distance(pick[0], pick[1]) <= 2 * clearance) return false;
  if (index >= 2) for (let i = 0; i <= 1; i += 1) {
    if (distance(pick[index], pick[i]) <= clearance) return false;
  }
  if (index === 3 && distance(pick[2], pick[3]) <= 2 * clearance) return false;
  return true;
}

function nearestGeometry(options, original, clearance) {
  const pick = [null, null, null, null];
  let best = null;
  let budget = 200000;
  const search = (index, score) => {
    if (best && score >= best.score) return;
    if (--budget < 0) return;
    if (index === 4) { best = { score, points: pick.slice() }; return; }
    for (const point of options[index]) {
      pick[index] = point;
      if (!compatible(pick, index, clearance)) continue;
      search(index + 1, score + distance(point, original[index]));
    }
    pick[index] = null;
  };
  search(0, 0);
  return best ? best.points : null;
}

export async function resolveContactClearance(simulation, initialReport, screenPositions, isCurrent) {
  const clearance = Number(simulation.clearance_um);
  const original = keys.map(key => simulation[key].map(Number));
  const affected = blockedIndices(initialReport, 4);
  if (!affected.size) return { simulation, adjustments: [] };
  const options = original.map((point, i) => affected.has(i) ? [] : [point]);
  for (const distances of [DISTANCES.slice(0, 2), DISTANCES.slice(2)]) {
    const candidates = [];
    for (const i of affected) for (const delta of distances) for (let axis = 0; axis < 3; axis++) for (const sign of [-1, 1]) {
      const point = [...original[i]]; point[axis] += delta * sign;
      candidates.push({ index: i, point, delta });
    }
    const blocked = new Set();
    for (let start = 0; start < candidates.length; start += 64) {
      const batch = candidates.slice(start, start + 64);
      const report = await screenPositions(batch.map(candidate => candidate.point));
      if (!isCurrent()) throw new Error('contact_draft_changed');
      for (const index of blockedIndices(report, batch.length)) blocked.add(start + index);
    }
    candidates.forEach((candidate, index) => { if (!blocked.has(index)) options[candidate.index].push(candidate.point); });
    const selected = nearestGeometry(options, original, clearance);
    if (selected) {
      const adjusted = { ...simulation, ...Object.fromEntries(keys.map((key, i) => [key, selected[i]])) };
      const adjustments = [...affected].map(i => ({ index: i, distance_um: distance(selected[i], original[i]) }));
      return { simulation: adjusted, adjustments };
    }
  }
  return null;
}