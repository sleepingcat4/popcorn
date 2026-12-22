import * as THREE from './vendor/three.module.js';
import { RoomEnvironment } from './vendor/RoomEnvironment.js';
import { makeKernel } from './kernel-geometry.js';

const holder = document.getElementById('kernel-logo');
if (holder) initialise().catch(() => holder.classList.remove('webgl-ready'));

async function initialise() {
  const canvas = document.getElementById('kernel-canvas');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' }); }
  catch { return; }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-1.9, 1.9, 1.9, -1.9, .1, 30);
  camera.position.set(2.4, 2.0, 6.5);camera.lookAt(0, .03, 0);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  const environment = pmrem.fromScene(room, .04);
  scene.environment = environment.texture;
  scene.environmentIntensity = .55;
  room.dispose();pmrem.dispose();
  scene.add(new THREE.HemisphereLight(0xfffaf0, 0xaaa9b9, 1.35));
  const key = new THREE.DirectionalLight(0xfff1d8, 3.1);
  key.position.set(-3.5, 5, 5);key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);key.shadow.camera.left = -3;key.shadow.camera.right = 3;
  key.shadow.camera.top = 3;key.shadow.camera.bottom = -3;key.shadow.normalBias = .025;key.shadow.bias = -.00025;
  scene.add(key);
  const fill = new THREE.DirectionalLight(0xc8dcf5, .65);fill.position.set(4, 1, -3);scene.add(fill);
  let randomSeed = 739;
  const random = () => { randomSeed = (Math.imul(randomSeed, 1664525) + 1013904223) >>> 0; return randomSeed / 4294967296; };
  const size = 256, data = new Uint8Array(size * size * 4), bump = new Uint8Array(size * size * 4);
  for (let i = 0; i < size * size; i++) {
    const n = random(), toast = random() < .0018, base = 237 + n * 18;
    data.set(toast ? [180, 143, 88, 255] : [base, base - 4, base - 17, 255], i * 4);
    const h = 105 + random() * 45;bump.set([h, h, h, 255], i * 4);
  }
  const texture = new THREE.DataTexture(data, size, size);texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;texture.needsUpdate = true;
  const bumpTexture = new THREE.DataTexture(bump, size, size);bumpTexture.wrapS = bumpTexture.wrapT = THREE.RepeatWrapping;bumpTexture.needsUpdate = true;
  const starch = new THREE.MeshPhysicalMaterial({color: 0xfff7df, map: texture, bumpMap: bumpTexture, bumpScale: .055,
    roughness: .88, metalness: 0, sheen: .12, sheenColor: new THREE.Color(0xfff6df), sheenRoughness: 1,
    transmission: .015, thickness: .12, attenuationColor: new THREE.Color(0xffedc4), attenuationDistance: 1.2});
  const toasted = new THREE.MeshStandardMaterial({color: 0xa16a29, roughness: .95, bumpMap: bumpTexture, bumpScale: .03});
  const crease = new THREE.MeshStandardMaterial({color: 0x75491f, roughness: 1});
  const cluster = new THREE.Group();scene.add(cluster);
  const poses = [
    {position: [-.14, .53, -.25], rotation: [.07, -.5, .22], scale: .88, seed: 1},
    {position: [-.64, -.42, .16], rotation: [-.1, .12, -.46], scale: .79, seed: 3},
    {position: [.67, -.24, .12], rotation: [.08, .36, .42], scale: .83, seed: 6},
  ];
  for (const pose of poses) {
    const group = new THREE.Group();group.position.set(...pose.position);group.rotation.set(...pose.rotation);group.scale.setScalar(pose.scale);
    const kernel = makeKernel(starch, pose.seed);group.add(kernel);
    const germ = new THREE.Mesh(new THREE.SphereGeometry(.115, 18, 12), toasted);germ.scale.set(1.05, .8, .45);germ.position.set(-.015, -.17, .54);group.add(germ);
    const seam = new THREE.Mesh(new THREE.TorusGeometry(.093, .015, 6, 20, Math.PI * 1.5), crease);seam.position.set(-.015, -.16, .592);seam.rotation.z = .4;group.add(seam);cluster.add(group);
  }
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(7, 7), new THREE.ShadowMaterial({opacity: .13}));
  floor.rotation.x = -Math.PI / 2;floor.position.y = -1.22;floor.receiveShadow = true;scene.add(floor);
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let visible = true, frame = 0, targetX = -.07, targetY = -.12;
  cluster.rotation.set(-.07, reduced ? -.12 : -.3, -.025);
  function draw() {
    frame = 0;
    if (!visible || document.hidden) return;
    cluster.rotation.x = THREE.MathUtils.lerp(cluster.rotation.x, targetX, .12);
    cluster.rotation.y = THREE.MathUtils.lerp(cluster.rotation.y, targetY, .12);
    renderer.render(scene, camera);holder.classList.add('webgl-ready');
    if (!reduced && (Math.abs(cluster.rotation.x - targetX) + Math.abs(cluster.rotation.y - targetY) > .0008)) frame = requestAnimationFrame(draw);
  }
  function invalidate() { if (!frame && visible && !document.hidden) frame = requestAnimationFrame(draw); }
  function resize() {
    const {width, height} = holder.getBoundingClientRect();if (!width || !height) return;
    renderer.setSize(width, height, false);const ratio = width / height;
    camera.left = -1.9 * ratio;camera.right = 1.9 * ratio;camera.updateProjectionMatrix();invalidate();
  }
  new ResizeObserver(resize).observe(holder);
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting;if (!visible && frame) { cancelAnimationFrame(frame);frame = 0; }else invalidate(); }).observe(holder);
  document.addEventListener('visibilitychange', () => { if (document.hidden && frame) { cancelAnimationFrame(frame);frame = 0; }else invalidate(); });
  if (!reduced) {
    const hero = holder.closest('.hero');
    hero.addEventListener('pointermove', event => { const r = hero.getBoundingClientRect();targetY = -.12 + ((event.clientX - r.left) / r.width - .5) * .22;targetX = -.07 + ((event.clientY - r.top) / r.height - .5) * .1;invalidate(); }, {passive: true});
    hero.addEventListener('pointerleave', () => { targetX = -.07;targetY = -.12;invalidate(); });
  }
  canvas.addEventListener('webglcontextlost', event => { event.preventDefault();holder.classList.remove('webgl-ready');visible = false;if (frame) cancelAnimationFrame(frame); });
  resize();
}
