import { useEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { useAvatarStore } from "../store.js";

// Home view: frames the head near the top of the screen and the body down to
// the shorts (closer + slightly lower target than the original fixed camera,
// which left the avatar sitting low with a lot of empty space above it).
const HOME = { position: [0, 0.24, 1.8], target: [0, -0.03, 0] };
// World half-height / half-width the home view should cover at the avatar's
// depth.  On narrow (portrait) windows the camera backs off so the torso and
// arms stay in frame instead of being cropped.
const HOME_HALF_HEIGHT = 0.44;
const HOME_HALF_WIDTH = 0.52;
// Keep the orbit pivot near the avatar so panning cannot lose the model.
const TARGET_LIMITS = { x: 0.5, yMin: -0.45, yMax: 0.6, z: 0.5 };

function homePose(camera) {
  // Prefer the window size: a `resize` event fires before R3F has updated
  // `camera.aspect`, so the camera prop would still hold the old aspect.
  const aspect =
    typeof window !== "undefined" && window.innerHeight > 0
      ? window.innerWidth / window.innerHeight
      : camera.aspect || 16 / 9;
  const widen = Math.max(1, HOME_HALF_WIDTH / aspect / HOME_HALF_HEIGHT);
  const [px, py, pz] = HOME.position;
  const [tx, ty, tz] = HOME.target;
  return {
    position: [
      tx + (px - tx) * widen,
      ty + (py - ty) * widen,
      tz + (pz - tz) * widen,
    ],
    target: [...HOME.target],
  };
}

// Mouse / touch camera controls for the viewer — purely visual, it never
// touches the robot state or avatar pose:
//   left-drag  = orbit around the avatar
//   right-drag = pan (screen-space)
//   wheel / pinch = zoom
//   double-click (or Settings button) = reset to the home view
export default function CameraControls() {
  const camera = useThree((state) => state.camera);
  const gl = useThree((state) => state.gl);
  const controlsRef = useRef(null);
  const resetSeq = useAvatarStore((state) => state.cameraResetSeq);
  const appliedSeq = useRef(resetSeq);
  // True once the user has orbited / panned / zoomed since the last home reset
  // (so a window resize only re-frames the view while it is still untouched).
  const movedRef = useRef(false);

  const applyHome = () => {
    const controls = controlsRef.current;
    if (!controls) return;
    const home = homePose(camera);
    // Flush leftover orbit / pan momentum first (damping off applies and
    // zeroes the pending deltas in one update), then jump to home so the
    // view lands exactly on the home framing instead of drifting past it.
    const damping = controls.enableDamping;
    controls.enableDamping = false;
    controls.update();
    camera.position.set(...home.position);
    controls.target.set(...home.target);
    controls.update();
    controls.enableDamping = damping;
    movedRef.current = false;
  };

  useEffect(() => {
    const controls = new OrbitControls(camera, gl.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.rotateSpeed = 0.85;
    controls.panSpeed = 0.7;
    controls.zoomSpeed = 0.9;
    controls.screenSpacePanning = true;
    controls.minDistance = 0.55;
    controls.maxDistance = 6.0;
    controls.minPolarAngle = 0.12;
    // Stop a bit below eye level so the camera never looks up from under the model.
    controls.maxPolarAngle = Math.PI * 0.62;
    controls.mouseButtons = {
      LEFT: THREE.MOUSE.ROTATE,
      MIDDLE: THREE.MOUSE.DOLLY,
      RIGHT: THREE.MOUSE.PAN,
    };
    controls.touches = { ONE: THREE.TOUCH.ROTATE, TWO: THREE.TOUCH.DOLLY_PAN };
    controlsRef.current = controls;
    applyHome();
    if (typeof window !== "undefined") {
      window.__avatarControls = controls;
      window.__avatarCamera = camera;
    }

    const onStart = () => {
      movedRef.current = true;
    };
    const onDoubleClick = () => useAvatarStore.getState().resetCamera();
    const onResize = () => {
      if (!movedRef.current) applyHome();
    };
    controls.addEventListener("start", onStart);
    gl.domElement.addEventListener("dblclick", onDoubleClick);
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      gl.domElement.removeEventListener("dblclick", onDoubleClick);
      controls.removeEventListener("start", onStart);
      controls.dispose();
      controlsRef.current = null;
    };
  }, [camera, gl]);

  useEffect(() => {
    if (resetSeq === appliedSeq.current) return;
    appliedSeq.current = resetSeq;
    applyHome();
  }, [resetSeq, camera]);

  useFrame(() => {
    const controls = controlsRef.current;
    if (!controls) return;
    const target = controls.target;
    target.x = THREE.MathUtils.clamp(target.x, -TARGET_LIMITS.x, TARGET_LIMITS.x);
    target.y = THREE.MathUtils.clamp(
      target.y,
      TARGET_LIMITS.yMin,
      TARGET_LIMITS.yMax
    );
    target.z = THREE.MathUtils.clamp(target.z, -TARGET_LIMITS.z, TARGET_LIMITS.z);
    controls.update();
  });

  return null;
}
