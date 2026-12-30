// A basic VR (WebXR) mode: the bookcase in front of you, a book opened by pointing at it, and pages turned with the
// controllers or a pinch. Everything here only runs while a VR session is on; outside it the app is unchanged.
// Ideas (not code) came from Study Engine's own VR prototype, src/book/xr in qiqstart/study-engine.
import * as THREE from 'three';
import { SHELF_Z, BASE_Y } from './shelf.js';

const CM = 0.016; // Folio's world is in centimetres; WebXR is in metres. 1.6x life size, so the spines are easier to make out
const CASE_AHEAD = 1.1; // metres from you to the front of the bookcase
const CASE_SHELF_Y = 1.15; // metres: the plank of the shelf you are on, about waist to chest height
const FRONT_Z = SHELF_Z + 5.55; // the plank's front edge (shelf.js)
const READ_DIST = 0.55; // metres from your eyes to the open book
const READ_DROP = 0.2; // metres below your eyes
const READ_WIDTH = 0.62; // metres across the open book
const READ_TILT = (-35 * Math.PI) / 180; // the book leans back, as a book held up to read
const SWIPE = 0.06; // metres a pinch must travel sideways to turn a page
const STICK = 0.6;
const PINCH_ON = 0.022;
const PINCH_OFF = 0.04;
const VR_TEX_MIN = 2048; // a page's image in VR is at least this tall (pixels)
const VR_TEX_MAX = 3072;

const _v = new THREE.Vector3();
const _v2 = new THREE.Vector3();
const _q = new THREE.Quaternion();
const _m = new THREE.Matrix4();
const _ray = new THREE.Raycaster();

/** Adds the Enter VR button when the browser can show immersive VR, and wires it up. */
export async function setupVR(app) {
  const xr = navigator.xr;
  if (!xr || typeof xr.isSessionSupported !== 'function') return null;
  let ok = false;
  try {
    ok = await xr.isSessionSupported('immersive-vr');
  } catch {
    ok = false;
  }
  if (!ok) return null;
  const vr = new VRMode(app);
  vr.addButton();
  app.vr = vr;
  return vr;
}

export class VRMode {
  constructor(app) {
    this.app = app;
    this.presenting = false;
    this.session = null;
    this.world = null;
    this.inputs = [];
    this.hover = null;
    this.stickTurned = [false, false];
    this.texFor = null;
  }

  addButton() {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'btn';
    b.id = 'vr-btn';
    b.textContent = 'Enter VR';
    b.hidden = true;
    // styled here rather than in css/app.css, which other open PRs also change
    b.style.cssText = 'position:fixed;right:16px;bottom:calc(16px + env(safe-area-inset-bottom, 0px));z-index:5';
    document.body.appendChild(b);
    // shown once the shelf is up, and never while a book is open on the flat screen
    const show = () => {
      b.hidden = this.presenting;
    };
    setTimeout(show, 800);
    b.addEventListener('click', () => this.enter().catch((err) => {
      console.warn('VR', err);
      this.app.ui.toast && this.app.ui.toast('VR could not start: ' + (err && err.message ? err.message : err));
    }));
    this.button = b;
  }

  async enter() {
    if (this.presenting) return;
    const app = this.app;
    const r = app.renderer;
    const session = await navigator.xr.requestSession('immersive-vr', { optionalFeatures: ['local-floor', 'hand-tracking'] });
    r.xr.enabled = true;
    r.xr.setReferenceSpaceType('local-floor');
    r.xr.setFramebufferScaleFactor(1);
    if (r.xr.setFoveation) r.xr.setFoveation(0.25); // a little softening at the edges, for the frame rate
    this.session = session;
    session.addEventListener('end', () => this.leave());
    this.enterScene();
    await r.xr.setSession(session);
    this.presenting = true;
    this.button.hidden = true;
    r.setAnimationLoop((t) => app.frame(t, true));
  }

  /** Puts the room into a group scaled to metres, and adds the controllers, hands and a floor. */
  enterScene() {
    const app = this.app;
    const scene = app.scene;
    const world = new THREE.Group();
    world.name = 'vr-world';
    for (const child of [...scene.children]) world.add(child);
    world.scale.setScalar(CM);
    // the bookcase stands CASE_AHEAD in front of you, its plank at CASE_SHELF_Y
    world.position.set(0, CASE_SHELF_Y - BASE_Y * CM, -CASE_AHEAD - FRONT_Z * CM);
    scene.add(world);
    this.world = world;

    // the flat screen's backdrop is drawn in screen space: in VR a plain room stands in for it
    this.stageWas = app.stage.mesh.visible;
    app.stage.mesh.visible = false;
    this.room = makeRoom(app);
    scene.add(this.room);
    // Folio's camera has a near plane of 1 (1 cm on the flat screen); in metres that would cut away the book you hold
    this.nearWas = app.camera.near;
    app.camera.near = 0.05;
    app.camera.updateProjectionMatrix();

    this.inputs = [];
    for (let i = 0; i < 2; i++) {
      const controller = app.renderer.xr.getController(i);
      const grip = app.renderer.xr.getControllerGrip(i);
      const hand = app.renderer.xr.getHand(i);
      const ray = makeRay();
      controller.add(ray);
      const dot = new THREE.Mesh(new THREE.SphereGeometry(0.006, 12, 8), new THREE.MeshBasicMaterial({ color: 0xffd27a }));
      dot.visible = false;
      scene.add(dot);
      const input = { index: i, controller, grip, hand, ray, dot, pinch: null, wasPinch: false };
      controller.addEventListener('connected', (e) => {
        input.source = e.data;
      });
      controller.addEventListener('disconnected', () => {
        input.source = null;
      });
      controller.addEventListener('selectstart', () => this.onSelectStart(input));
      controller.addEventListener('selectend', () => this.onSelectEnd(input));
      controller.addEventListener('squeezestart', () => this.closeBook());
      scene.add(controller, grip, hand);
      addHandDots(hand);
      this.inputs.push(input);
    }
    scene.background = new THREE.Color(0x1b1714);
  }

  leave() {
    const app = this.app;
    const scene = app.scene;
    this.presenting = false;
    app.renderer.setAnimationLoop(null);
    if (this.world) {
      for (const child of [...this.world.children]) scene.add(child);
      scene.remove(this.world);
      this.world = null;
    }
    for (const input of this.inputs) {
      scene.remove(input.controller, input.grip, input.hand, input.dot);
      input.dot.geometry.dispose();
    }
    this.inputs = [];
    if (this.room) {
      scene.remove(this.room);
      this.room = null;
    }
    app.stage.mesh.visible = this.stageWas !== false;
    if (this.nearWas) {
      app.camera.near = this.nearWas;
      app.camera.updateProjectionMatrix();
    }
    scene.background = null;
    this.session = null;
    this.hover = null;
    this.texFor = null;
    if (this.button) this.button.hidden = false;
    app.resize();
    app.invalidate();
    requestAnimationFrame((t) => app.frame(t));
  }

  closeBook() {
    const rd = this.app.reader;
    if (rd.isOpen && rd.phase !== 'closing') rd.close();
  }

  // ------------------------------------------------------------------ pointing
  /** Where an input points from, in metres (world space of the VR scene). */
  rayOf(input, origin, dir) {
    const c = input.controller;
    c.updateMatrixWorld();
    origin.setFromMatrixPosition(c.matrixWorld);
    dir.set(0, 0, -1).transformDirection(c.matrixWorld);
    return origin;
  }

  /** The shelf book under an input's ray, if any. */
  pickShelf(input) {
    this.rayOf(input, _v, _v2);
    _ray.set(_v, _v2);
    const objs = [];
    for (const row of this.app.shelf.rows) for (const e of row.entries) if (e.slot.visible && e.model) objs.push(...e.model.pickables());
    const hit = _ray.intersectObjects(objs, false)[0];
    return hit ? { entry: hit.object.userData.entry, point: hit.point.clone(), distance: hit.distance } : null;
  }

  onSelectStart(input) {
    const rd = this.app.reader;
    this.rayOf(input, _v, _v2);
    input.press = { x: _v.x, y: _v.y, z: _v.z, dx: _v2.x, t: performance.now(), turned: false };
    if (rd.isOpen) return; // decided on release: a press turns forward, a sideways sweep turns either way
    const hit = this.pickShelf(input);
    if (hit && hit.entry) this.choose(hit.entry);
  }

  onSelectEnd(input) {
    const rd = this.app.reader;
    const p = input.press;
    input.press = null;
    if (!p || !rd.isOpen || rd.phase !== 'reading' || p.turned) return;
    // a plain trigger press on the open book turns on
    if (!(input.source && input.source.hand)) this.turn(rd.meta && rd.meta.rtl ? -1 : 1);
  }

  /** A book on the shelf: bring it forward, or open it if it is already facing you. */
  choose(entry) {
    const app = this.app;
    const shelf = app.shelf;
    if (app.reader.isOpen) return;
    if (entry.row !== shelf.r) return void shelf.selectById(entry.meta.id);
    const i = shelf.entryIndex(entry);
    if (i === shelf.selected && Math.abs(entry.yaw) < 0.3) app.openSelected();
    else shelf.select(i);
  }

  /** dir: +1 turns the leaf on the right over to the left (next, in a book read left to right). */
  turn(dir) {
    const rd = this.app.reader;
    if (!rd.isOpen || rd.phase !== 'reading') return false;
    const ok = dir > 0 ? rd.next() : rd.prev();
    this.app.invalidate();
    return ok;
  }

  // ------------------------------------------------------------------ each frame
  update() {
    const app = this.app;
    if (!this.presenting) return;
    const rd = app.reader;
    this.placeOpenBook();
    this.sharpenPages();

    let hover = null;
    this.inputs.forEach((input, k) => {
      const source = input.source;
      const isHand = !!(source && source.hand);
      input.ray.visible = !!source && !isHand;
      // thumbstick: left / right turns back / on
      const gp = source && source.gamepad;
      if (gp && gp.axes && gp.axes.length >= 4) {
        const x = gp.axes[2];
        if (Math.abs(x) > STICK && !this.stickTurned[k]) {
          this.stickTurned[k] = true;
          if (rd.isOpen) this.turn(x > 0 ? 1 : -1);
            } else if (Math.abs(x) < STICK * 0.5) this.stickTurned[k] = false;
        const y = gp.axes[3];
        if (app.shelf.mode === 'case' && !rd.isOpen && Math.abs(y) > 0.8 && !input.stickY) {
          input.stickY = true;
          app.shelf.stepRow(y > 0 ? 1 : -1);
        } else if (Math.abs(y) < 0.4) input.stickY = false;
      }

      // hands: a pinch is a press; moving it sideways while pinched turns pages
      if (isHand) this.updateHand(input);
      if (isHand && input.hand.userData.dot) input.hand.userData.dot();

      // a sideways sweep while pressed (controller or hand) on the open book turns a page
      if (input.press && rd.isOpen && !input.press.turned) {
        this.rayOf(input, _v, _v2);
        const dx = _v.x - input.press.x;
        if (Math.abs(dx) > SWIPE) {
          input.press.turned = true;
          // sweeping to the left pulls the right-hand leaf over
          this.turn(dx < 0 ? 1 : -1);
        }
      }

      // the laser and its dot
      if (source && !rd.isOpen) {
        const hit = this.pickShelf(input);
        if (hit) {
          hover = hit.entry;
          input.dot.visible = true;
          input.dot.position.copy(hit.point);
          input.ray.scale.z = hit.distance;
        } else {
          input.dot.visible = false;
          input.ray.scale.z = 3;
        }
      } else {
        input.dot.visible = false;
        input.ray.scale.z = 3;
      }
    });
    this.hover = hover;
  }

  updateHand(input) {
    const hand = input.hand;
    const thumb = hand.joints && hand.joints['thumb-tip'];
    const index = hand.joints && hand.joints['index-finger-tip'];
    if (!thumb || !index || (!thumb.visible && !index.visible)) return;
    const d = thumb.position.distanceTo(index.position);
    const pinched = input.wasPinch ? d < PINCH_OFF : d < PINCH_ON;
    // the controller's own select events also fire for a pinch on most browsers; this is only for the sweep,
    // so it uses its own record when no press came through
    if (pinched && !input.wasPinch && !input.press) {
      input.press = { x: (thumb.position.x + index.position.x) / 2, y: 0, z: 0, t: performance.now(), turned: false, own: true };
      input.pinchMid = new THREE.Vector3().addVectors(thumb.position, index.position).multiplyScalar(0.5);
      input.press.x = input.pinchMid.x;
      if (!this.app.reader.isOpen) {
        const hit = this.pickShelf(input);
        if (hit && hit.entry) this.choose(hit.entry);
      }
    }
    if (pinched && input.press && input.press.own) {
      const x = (thumb.position.x + index.position.x) / 2;
      const rd = this.app.reader;
      if (rd.isOpen && !input.press.turned && Math.abs(x - input.press.x) > SWIPE) {
        input.press.turned = true;
        this.turn(x < input.press.x ? 1 : -1);
      }
    }
    if (!pinched && input.wasPinch && input.press && input.press.own) input.press = null;
    input.wasPinch = pinched;
  }

  /** The open book floats in front of your eyes, a comfortable reading distance away. */
  placeOpenBook() {
    const app = this.app;
    const rd = app.reader;
    if (!rd.isOpen || !rd.root.visible || !this.world) return;
    const cam = app.renderer.xr.getCamera();
    cam.updateMatrixWorld();
    cam.getWorldPosition(_v);
    cam.getWorldQuaternion(_q);
    _v2.set(0, 0, -1).applyQuaternion(_q);
    _v2.y = 0;
    if (_v2.lengthSq() < 1e-6) _v2.set(0, 0, -1);
    _v2.normalize();
    const target = _v.clone().addScaledVector(_v2, READ_DIST);
    target.y -= READ_DROP;
    const yaw = Math.atan2(_v2.x, _v2.z) + Math.PI; // the book's front (+z) faces you

    const d = rd.d;
    const openW = 2 * (d.Wp + (d.ov || 0)) || 30;
    const s = READ_WIDTH / (openW * CM); // root scale, in Folio units
    const root = rd.root;
    root.quaternion.setFromEuler(new THREE.Euler(READ_TILT, yaw, 0, 'YXZ'));
    root.scale.setScalar(s);
    // the root is placed by the gutter, a little above the boards (reader-fit.js readPose)
    _m.compose(new THREE.Vector3(), root.quaternion, new THREE.Vector3(s, s, s));
    const anchor = new THREE.Vector3(0, 0, d.tp * 0.25).sub(d.center).applyMatrix4(_m).multiplyScalar(CM);
    // metres: world group transform
    this.world.updateMatrixWorld();
    const local = target.clone().sub(anchor);
    this.world.worldToLocal(local);
    root.position.copy(local);
    root.updateMatrixWorld(true);
  }

  /** Pages in VR are drawn finer than the flat screen asked for, within a budget. */
  sharpenPages() {
    const rd = this.app.reader;
    if (!rd.isOpen || !rd.d) return;
    if (this.texFor === rd.visit) return;
    if (rd.phase !== 'reading') return;
    this.texFor = rd.visit;
    const want = Math.min(VR_TEX_MAX, Math.max(VR_TEX_MIN, rd.texH || 0));
    if (want > rd.texH) {
      rd.texH = want;
      rd.prefetchSpread(rd.s, 1);
    }
  }
}

function makeRay() {
  const g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, 0, -1)]);
  const line = new THREE.Line(g, new THREE.LineBasicMaterial({ color: 0xffd27a, transparent: true, opacity: 0.8 }));
  line.name = 'vr-ray';
  return line;
}

function addHandDots(hand) {
  // small dots at the joints, so your hands show (three.js adds a joint object per joint when the hand connects)
  const geo = new THREE.SphereGeometry(0.007, 8, 6);
  const mat = new THREE.MeshBasicMaterial({ color: 0xe8dcc8 });
  // (the joints exist only once the hand is tracked, so this is checked every frame and done once)
  hand.userData.dot = () => {
    if (hand.userData.dotted || !hand.joints) return;
    const names = Object.keys(hand.joints);
    if (!names.length) return;
    hand.userData.dotted = true;
    for (const name of names) hand.joints[name].add(new THREE.Mesh(geo, mat));
  };
}

function makeRoom(app) {
  const g = new THREE.Group();
  g.name = 'vr-room';
  const dark = app.theme === 'dark';
  const floor = new THREE.Mesh(new THREE.CircleGeometry(6, 48), new THREE.MeshBasicMaterial({ color: dark ? 0x1a1512 : 0x6b4a32 }));
  floor.rotation.x = -Math.PI / 2;
  g.add(floor);
  const wall = new THREE.Mesh(new THREE.CylinderGeometry(6, 6, 4, 48, 1, true), new THREE.MeshBasicMaterial({ color: dark ? 0x120f0d : 0xd9cfc0, side: THREE.BackSide }));
  wall.position.y = 2;
  g.add(wall);
  return g;
}
