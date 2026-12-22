import { useEffect, useRef, useState } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import { useAvatarStore } from "../store.js";
import { getMouthLevel, isSpeaking } from "../lipSync.js";

// Mouth shapes cycled while the TTS audio is loud (mostly open "aa" — natural
// for Burmese — with a few rounded / spread vowels for variety).
const VISEMES = ["aa", "aa", "oh", "aa", "ee", "aa", "ih", "ou", "aa", "oh"];
const MOUTH_NAMES = ["aa", "ih", "ee", "oh", "ou"];
const EMOTIONS = ["happy", "sad", "angry", "surprised", "relaxed"];
const SYLLABLES_PER_SEC = 8;
const WAVE_SEC = 2.0;

// Per-emotion body language (head / torso / arms), weighted by each damped
// expression value so switching mood blends smoothly.  Radians; pitch / roll
// get the VRM 0.x `sign` flip when applied.
const EMO_BODY = {
  happy: { neckX: -0.03, neckZ: 0.06, chestX: -0.02, spineX: -0.015, armOpen: 0.08, elbow: 0.0 },
  sad: { neckX: 0.10, neckZ: -0.04, chestX: 0.05, spineX: 0.04, armOpen: -0.12, elbow: 0.12 },
  angry: { neckX: 0.05, neckZ: -0.03, chestX: -0.02, spineX: 0.01, armOpen: -0.05, elbow: 0.10 },
  surprised: { neckX: -0.08, neckZ: 0.0, chestX: -0.03, spineX: -0.02, armOpen: 0.22, elbow: 0.0 },
  relaxed: { neckX: 0.02, neckZ: 0.05, chestX: 0.01, spineX: 0.0, armOpen: 0.03, elbow: 0.05 },
};

const tmpEuler = new THREE.Euler();

function damp(current, target, lambda, delta) {
  return current + (target - current) * (1 - Math.exp(-lambda * delta));
}

function mix(a, b, w) {
  return a + (b - a) * w;
}

function loadVRM(url) {
  return new Promise((resolve, reject) => {
    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));
    loader.load(
      url,
      (gltf) => {
        const vrm = gltf.userData.vrm;
        if (!vrm) {
          reject(new Error("VRM data missing"));
          return;
        }
        // Performance + sanity, same as the VRM examples.
        VRMUtils.removeUnnecessaryVertices(gltf.scene);
        VRMUtils.combineSkeletons(gltf.scene);
        VRMUtils.combineMorphs(vrm);
        // VRM 0.x models face -Z: turn them to face the camera like VRM 1.0.
        VRMUtils.rotateVRM0(vrm);
        vrm.scene.traverse((obj) => {
          obj.frustumCulled = false;
        });
        // Put the head at a fixed height so any model (any scale) is framed
        // the same way by the fixed camera.
        vrm.scene.updateMatrixWorld(true);
        const head = vrm.humanoid?.getNormalizedBoneNode("head");
        let offsetY = -1.33;
        if (head) {
          const position = new THREE.Vector3();
          head.getWorldPosition(position);
          if (Number.isFinite(position.y) && position.y > 0.5) {
            offsetY = 0.12 - position.y;
          }
        }
        resolve({ vrm, offsetY });
      },
      undefined,
      (error) => reject(error)
    );
  });
}

export default function Avatar({ url, onReady, onError }) {
  const { camera } = useThree();
  const [loaded, setLoaded] = useState(null);
  const ref = useRef(null);
  const readyRef = useRef({ onReady, onError });
  readyRef.current = { onReady, onError };

  useEffect(() => {
    camera.position.set(0, 0.3, 2.35);
    camera.lookAt(0, 0.1, 0);
  }, [camera]);

  useEffect(() => {
    let alive = true;
    let owned = null;
    setLoaded(null);
    ref.current = null;
    loadVRM(url)
      .then(({ vrm, offsetY }) => {
        if (!alive) {
          VRMUtils.deepDispose(vrm.scene);
          return;
        }
        owned = vrm;
        ref.current = createRig(vrm);
        setLoaded({ vrm, offsetY });
        readyRef.current.onReady?.();
      })
      .catch((error) => {
        if (alive) readyRef.current.onError?.(String(error?.message || error));
      });
    return () => {
      alive = false;
      if (owned) {
        VRMUtils.deepDispose(owned.scene);
        owned = null;
      }
    };
  }, [url]);

  useFrame((state, rawDelta) => {
    const delta = Math.min(rawDelta, 0.1);
    const t = state.clock.elapsedTime;
    const store = useAvatarStore.getState();

    const speakingNow = isSpeaking();
    if (speakingNow !== store.speaking) store.setSpeaking(speakingNow);

    const rig = ref.current;
    if (!rig) return;
    const { vrm, mouth, emotion, pose, sign } = rig;
    const em = vrm.expressionManager;
    const level = getMouthLevel();

    const setExpression = (name, value) => {
      if (em.getExpression(name)) em.setValue(name, value);
    };

    // ---- mouth: lip-sync from the TTS audio stream ----
    const syllable = Math.floor(t * SYLLABLES_PER_SEC);
    const viseme = VISEMES[syllable % VISEMES.length];
    for (const name of MOUTH_NAMES) {
      const target = name === viseme ? level : 0;
      const current = mouth[name] || 0;
      const next = damp(current, target, target > current ? 24 : 11, delta);
      mouth[name] = next;
      setExpression(name, next);
    }

    // ---- blink: random interval, ~0.16 s closed ----
    pose.blinkTimer -= delta;
    if (pose.blinkTimer <= 0) {
      pose.blinkTimer = 2.4 + Math.random() * 3.4;
      pose.blink = 1;
    }
    let blink = 0;
    if (pose.blink > 0) {
      pose.blink = Math.max(0, pose.blink - delta / 0.16);
      blink = Math.sin(Math.PI * (1 - pose.blink));
    }
    setExpression("blinkLeft", blink);
    setExpression("blinkRight", blink);

    // ---- emotion ----
    const wanted = store.emotion || "neutral";
    for (const name of EMOTIONS) {
      const target = name === wanted ? 1 : 0;
      const current = emotion[name] || 0;
      const next = damp(current, target, 6, delta);
      emotion[name] = next;
      setExpression(name, next);
    }

    // ---- emotion body language (head / torso / arms) ----
    // Additive offsets on top of the state pose, weighted by the damped
    // emotion values above so a mood change eases in and out.
    let emoNeckX = 0;
    let emoNeckY = 0;
    let emoNeckZ = 0;
    let emoChestX = 0;
    let emoSpineX = 0;
    let emoArmOpen = 0;
    let emoElbow = 0;
    for (const name of EMOTIONS) {
      const w = emotion[name] || 0;
      if (w < 0.001) continue;
      const body = EMO_BODY[name];
      emoNeckX += body.neckX * w;
      emoNeckZ += body.neckZ * w;
      emoChestX += body.chestX * w;
      emoSpineX += body.spineX * w;
      emoArmOpen += body.armOpen * w;
      emoElbow += body.elbow * w;
    }
    // Small rhythmic accents so the mood pose feels alive: happy bobs, sad
    // sways slowly, angry has a faint tense tremble.
    emoNeckX +=
      emotion.happy * 0.022 * Math.sin(t * 2.6) +
      emotion.sad * 0.02 * Math.sin(t * 0.55);
    emoNeckY +=
      emotion.happy * 0.035 * Math.sin(t * 1.8) +
      emotion.sad * 0.03 * Math.sin(t * 0.45) +
      emotion.angry * 0.035 * Math.sin(t * 5.5);

    // ---- body: breathing + small state poses (normalized bones) ----
    // VRM 0.x models face -Z in their own space, so pitch / roll / arm axes
    // are mirrored compared with VRM 1.0 (`sign` = -1 for VRM 0.x).
    const mode = store.enabled ? store.mode : "idle";
    const breathe = Math.sin(t * 1.5);
    let neckX = 0.02 * Math.sin(t * 0.9) * sign;
    let neckY = 0.04 * Math.sin(t * 0.45) * sign;
    let neckZ = 0.015 * Math.sin(t * 0.6) * sign;
    let chestX = 0.02 * breathe * sign;
    let spineX = 0.012 * Math.sin(t * 1.5 + 0.5) * sign;
    if (mode === "listening") {
      // Slow attentive nods while the user talks.
      const nod = Math.pow(Math.max(0, Math.sin(t * 2.0)), 8);
      neckX = (0.055 + 0.075 * nod) * sign;
      neckY = 0.02 * Math.sin(t * 1.2) * sign;
      neckZ = 0.05 * sign;
      chestX = 0.035 * sign;
    } else if (mode === "thinking") {
      neckX = -0.07 * sign;
      neckY = (0.1 + 0.03 * Math.sin(t * 0.8)) * sign;
      neckZ = -0.03 * sign;
    } else if (speakingNow) {
      neckX = 0.03 * Math.sin(t * 8) * (0.35 + level) * sign;
      neckY = 0.025 * Math.sin(t * 3.1) * sign;
      neckZ = 0.02 * Math.sin(t * 4.3) * sign;
    }
    neckX += emoNeckX * sign;
    neckY += emoNeckY * sign;
    neckZ += emoNeckZ * sign;
    chestX += emoChestX * sign;
    spineX += emoSpineX * sign;
    pose.neckX = damp(pose.neckX, neckX, 5, delta);
    pose.neckY = damp(pose.neckY, neckY, 5, delta);
    pose.neckZ = damp(pose.neckZ, neckZ, 5, delta);
    pose.chestX = damp(pose.chestX, chestX, 4, delta);
    pose.spineX = damp(pose.spineX, spineX, 4, delta);

    applyBone(vrm, "neck", pose.neckX, pose.neckY, pose.neckZ);
    applyBone(vrm, "chest", pose.chestX, 0, 0);
    applyBone(vrm, "spine", pose.spineX, 0, 0);

    // ---- arms: relaxed by the sides instead of the VRM rest T-pose ----
    // Emotion opens the arms a little (surprised / happy) or tucks them in
    // (sad / angry) and bends the elbows (sad / angry / relaxed).
    const armSway = 0.025 * Math.sin(t * 1.2) * sign;

    // Procedural hand gestures (no .vrma clips needed), blended on top of the
    // relaxed + emotion arm pose with damped weights:
    //   wave    – right-hand greeting when the session starts (enabled on)
    //   think   – right hand to the chin while the robot is thinking
    //   talk    – both hands beat softly while the robot is speaking
    if (store.enabled && !pose.wasEnabled) pose.waveT = 0;
    pose.wasEnabled = store.enabled;
    pose.thinkW = damp(pose.thinkW, mode === "thinking" && !speakingNow ? 1 : 0, 4, delta);
    pose.talkW = damp(pose.talkW, speakingNow ? 1 : 0, 5, delta);
    let waveW = 0;
    let waveOsc = 0;
    if (pose.waveT >= 0) {
      pose.waveT += delta;
      if (pose.waveT >= WAVE_SEC) {
        pose.waveT = -1;
      } else {
        waveW = Math.sin(Math.PI * Math.min(1, pose.waveT / WAVE_SEC));
        waveOsc = Math.sin(pose.waveT * 13.5);
      }
    }
    const talkBeat = Math.sin(t * 5.2) * (0.25 + 0.75 * level);
    const talkBeat2 = Math.sin(t * 5.2 + 1.4) * (0.25 + 0.75 * level);

    // Targets in VRM 1.0 convention (sign is applied when damping).
    // Upper arm: Z raises/lowers in the frontal plane, Y swings forward/back.
    // Forearm (elbow hinge): Z bends in the frontal plane (elbow X would only
    // twist the arm).
    let lZ = -1.05 + emoArmOpen;
    let rZ = 1.05 - emoArmOpen;
    let lY = -0.14;
    let rY = 0.14;
    let lElbowZ = -emoElbow;
    let rElbowZ = emoElbow;

    if (pose.thinkW > 0.001) {
      // Right hand up to the chin: upper arm swung forward, elbow folded up.
      const w = pose.thinkW;
      rZ = mix(rZ, 0.8, w);
      rY = mix(rY, 1.4, w);
      rElbowZ = mix(rElbowZ, -2.7, w);
    }
    if (pose.talkW > 0.001) {
      // Both hands forward at belly height, beating softly with the speech level.
      const w = pose.talkW;
      lZ = mix(lZ, -1.2, w);
      rZ = mix(rZ, 1.2, w);
      lY = mix(lY, -1.4 + 0.08 * talkBeat, w);
      rY = mix(rY, 1.4 - 0.08 * talkBeat2, w);
      lElbowZ = mix(lElbowZ, 2.0 + 0.1 * talkBeat, w);
      rElbowZ = mix(rElbowZ, -2.0 - 0.1 * talkBeat2, w);
    }
    let rHandX = 0;
    if (waveW > 0.001) {
      // Right arm raised beside the head, forearm waving side to side.
      rZ = mix(rZ, 0.35, waveW);
      rY = mix(rY, 0.2, waveW);
      rElbowZ = mix(rElbowZ, -2.1 + 0.4 * waveOsc, waveW);
      // Turn the palm toward the viewer while waving.
      rHandX = 1.5 * waveW;
    }

    pose.leftArmZ = damp(pose.leftArmZ, lZ * sign + armSway, 5, delta);
    pose.rightArmZ = damp(pose.rightArmZ, rZ * sign - armSway, 5, delta);
    pose.leftArmY = damp(pose.leftArmY, lY, 5, delta);
    pose.rightArmY = damp(pose.rightArmY, rY, 5, delta);
    pose.leftElbowZ = damp(pose.leftElbowZ, lElbowZ * sign, 6, delta);
    pose.rightElbowZ = damp(pose.rightElbowZ, rElbowZ * sign, 6, delta);
    pose.rightHandX = damp(pose.rightHandX, rHandX * sign, 6, delta);
    applyBone(vrm, "leftUpperArm", 0, pose.leftArmY, pose.leftArmZ);
    applyBone(vrm, "rightUpperArm", 0, pose.rightArmY, pose.rightArmZ);
    applyBone(vrm, "leftLowerArm", 0, 0, pose.leftElbowZ);
    applyBone(vrm, "rightLowerArm", 0, 0, pose.rightElbowZ);
    applyBone(vrm, "rightHand", pose.rightHandX, 0, 0);

    // Debug handle (browser console / automated checks).
    if (typeof window !== "undefined") {
      window.__avatarPose = pose;
      window.__avatarVrm = vrm;
    }

    vrm.update(delta);
  });

  if (!loaded) return null;
  return (
    <group position={[0, loaded.offsetY, 0]}>
      <primitive object={loaded.vrm.scene} />
    </group>
  );
}

function createRig(vrm) {
  return {
    vrm,
    sign: vrm.meta?.metaVersion === "0" ? -1 : 1,
    mouth: { aa: 0, ih: 0, ee: 0, oh: 0, ou: 0 },
    emotion: { happy: 0, sad: 0, angry: 0, surprised: 0, relaxed: 0 },
    pose: {
      blink: 0,
      blinkTimer: 1.5 + Math.random() * 2.5,
      neckX: 0,
      neckY: 0,
      neckZ: 0,
      chestX: 0,
      spineX: 0,
      leftArmZ: 0,
      rightArmZ: 0,
      leftArmY: 0,
      rightArmY: 0,
      leftElbowZ: 0,
      rightElbowZ: 0,
      rightHandX: 0,
      thinkW: 0,
      talkW: 0,
      waveT: -1,
      wasEnabled: false,
    },
  };
}

function applyBone(vrm, name, x, y, z) {
  const bone = vrm.humanoid?.getNormalizedBoneNode(name);
  if (!bone) return;
  tmpEuler.set(x, y, z);
  bone.quaternion.setFromEuler(tmpEuler);
}
