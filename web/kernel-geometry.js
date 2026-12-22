import { MarchingCubes } from './vendor/MarchingCubes.js';

// A smooth union of uneven lobes produces one continuous popped-starch surface.
// A small subtraction exposes the toasted kernel cavity instead of a round blob.
export function makeKernel(material, seed = 0, resolution = 38) {
  const mesh = new MarchingCubes(resolution, material, true, false, 18000);
  mesh.isolation = 0;
  const s = Math.sin(seed * 1.71);
  const lobes = [
    [0, 0, 0, .49, 1, 1, .9],
    [-.37, .08, -.02, .44, 1.05, .86, 1],
    [.36, .12, .02, .43, .9, 1.08, .9],
    [.02 + s * .06, .4, -.04, .41, 1.04, .87, .94],
    [-.08, .04, -.37, .38, 1, 1.1, .87],
    [.05, -.34, .12, .39, 1.03, .86, .95],
    [-.14, .08, .34, .34, 1.07, .9, .88],
  ];
  const smoothMin = (a, b, k) => {
    const h = Math.max(k - Math.abs(a - b), 0) / k;
    return Math.min(a, b) - h * h * k * .25;
  };
  for (let z = 0; z < resolution; z++) {
    const pz = z / resolution * 2 - 1;
    for (let y = 0; y < resolution; y++) {
      const py = y / resolution * 2 - 1;
      for (let x = 0; x < resolution; x++) {
        const px = x / resolution * 2 - 1;
        let d = 10;
        for (const [cx, cy, cz, r, sx, sy, sz] of lobes) {
          const distance = (Math.hypot((px - cx) / sx, (py - cy) / sy, (pz - cz) / sz) - r) * Math.min(sx, sy, sz);
          d = smoothMin(d, distance, .14);
        }
        d += .014 * Math.sin(px * 26 + seed) * Math.sin(py * 23 - seed) * Math.sin(pz * 21 + seed)
           + .022 * Math.sin(px * 9 + py * 7 + seed) * Math.cos(pz * 11 - py * 5);
        const cavity = Math.hypot(px + .015, py + .17, (pz - .64) * 1.05) - .16;
        d = Math.max(d, -cavity);
        mesh.field[x + y * resolution + z * resolution * resolution] = -d;
      }
    }
  }
  mesh.update();
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}
