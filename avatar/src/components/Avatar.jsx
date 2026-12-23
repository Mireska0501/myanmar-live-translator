import { useEffect, useRef, useState } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import { useAvatarStore } from "../store.js";
import { getMouthShape, isSpeaking } from "../lipSync.js";
import {
  flutterReaction,
  playReaction,
  unlockAudio,
} from "../reactionVoice.js";
import { requestPokeReply } from "../models.js";

// Mouth shapes driven by the TTS audio (see lipSync.js): "aa" always carries
// the opening, a second shape (ih / ee / oh / ou) blends in from the vowel
// colour of the current frame, alternating slowly for variety.  Blending two
// shapes also gives a clearly visible open mouth on models whose single
// "aa" blend shape is subtle.
const MOUTH_NAMES = ["aa", "ih", "ee", "oh", "ou"];
const EMOTIONS = ["happy", "sad", "angry", "surprised", "relaxed"];
const SYLLABLES_PER_SEC = 7.5;
const WAVE_SEC = 2.0;
const REACTION_SEC = 1.8;

// Poke reactions: expression added on top of the current mood, plus a small
// body language accent (applied in useFrame).
const REACT_EXPR = {
  head: { surprised: 1 },
  face: { happy: 1 },
  body: { angry: 0.85 },
};
// Moods that may come back with an LLM poke reply (tier 3) and override the
// default per-zone expression above.
const REACT_EMOTIONS = ["happy", "sad", "angry", "surprised", "relaxed"];
// Used when the voice manifest has no line for a kind (e.g. config missing).
const FALLBACK_LINES = {
  head: ["ဟယ်! လန့်သွားတယ်", "ဘာလဲ ခင်ဗျာ?"],
  face: ["ဟီးဟီး ချော့မနေပါနဲ့", "ရှက်သွားတယ် နော်"],
  body: ["မနှောက်ပါနဲ့ဦး", "ဘာကူညီပေးရမလဲ"],
};

const tmpHead = new THREE.Vector3();
const tmpLook = new THREE.Vector3();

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

function clamp01(value) {
  return Math.max(0, Math.min(1, value));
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

export default function Avatar({ url, voice, onReady, onError }) {
  const { camera, gl } = useThree();
  const [loaded, setLoaded] = useState(null);
  const ref = useRef(null);
  const readyRef = useRef({ onReady, onError });
  readyRef.current = { onReady, onError };
  const voiceRef = useRef(voice);
  voiceRef.current = voice;
  // Incremented on every poke; a late LLM reply (tier 3) is only applied when
  // no newer poke has happened since (even if the canned bubble already
  // cleared while the LLM was thinking).
  const pokeSeqRef = useRef(0);
  const pointerRef = useRef({
    hover: false,
    hasLook: false,
    lookPoint: new THREE.Vector3(0, 0.1, 2.35),
    downX: 0,
    downY: 0,
    downT: 0,
  });

  // Pointer interaction (purely visual — never touches the robot state):
  //   hover  → eyes + a gentle head turn follow the cursor
  //   click  → poke reaction: speech bubble, expression/gesture, voice clip
  // A click is only a poke when the pointer barely moved (not an orbit drag).
  useEffect(() => {
    const el = gl.domElement;
    const raycaster = new THREE.Raycaster();
    const ndc = new THREE.Vector2();
    const center = new THREE.Vector3(0, 0.1, 0);
    const headPos = new THREE.Vector3();

    const setRay = (event) => {
      const rect = el.getBoundingClientRect();
      ndc.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      ndc.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(ndc, camera);
    };
    const firstHit = () => {
      const rig = ref.current;
      if (!rig) return null;
      const hits = raycaster.intersectObject(rig.vrm.scene, true);
      return hits.length ? hits[0] : null;
    };
    const updateLook = (hit) => {
      const pointer = pointerRef.current;
      pointer.hover = Boolean(hit);
      if (hit) {
        // Point on the pointer ray at roughly the avatar's depth.
        const depth = camera.position.distanceTo(center);
        pointer.lookPoint
          .copy(raycaster.ray.origin)
          .addScaledVector(raycaster.ray.direction, depth);
        pointer.hasLook = true;
      } else {
        pointer.hasLook = false;
      }
      el.style.cursor = hit ? "pointer" : "";
    };
    const onMove = (event) => {
      setRay(event);
      updateLook(firstHit());
    };
    const onLeave = () => {
      const pointer = pointerRef.current;
      pointer.hover = false;
      pointer.hasLook = false;
      el.style.cursor = "";
    };
    const onDown = (event) => {
      unlockAudio(); // user gesture: lets reaction clips play later
      const pointer = pointerRef.current;
      pointer.downX = event.clientX;
      pointer.downY = event.clientY;
      pointer.downT = performance.now();
    };
    const onUp = (event) => {
      if (event.button !== 0) return;
      if (event.detail > 1) {
        // Second click of a double-click: that gesture resets the camera,
        // it should not fire a second poke.
        pointerRef.current.downT = 0;
        return;
      }
      const pointer = pointerRef.current;
      if (!pointer.downT) return;
      const moved = Math.hypot(
        event.clientX - pointer.downX,
        event.clientY - pointer.downY
      );
      const held = performance.now() - pointer.downT;
      pointer.downT = 0;
      if (moved > 6 || held > 700) return; // camera drag / long press
      setRay(event);
      const hit = firstHit();
      const rig = ref.current;
      if (!hit || !rig) return;

      let headY = 0.12;
      if (rig.headBone) {
        rig.headBone.getWorldPosition(headPos);
        headY = headPos.y;
      }
      let kind = "body";
      if (hit.point.y > headY - 0.035) kind = "head";
      else if (hit.point.y > headY - 0.115) kind = "face";

      const manifest = voiceRef.current?.kinds?.[kind] || [];
      const withVoice = manifest.filter((item) => item && item.url && item.text);
      const pool = withVoice.length
        ? withVoice
        : manifest.filter((item) => item && item.text);
      const pick = pool.length ? pool[Math.floor(Math.random() * pool.length)] : null;
      const fallback = FALLBACK_LINES[kind] || FALLBACK_LINES.body;
      const text =
        pick?.text || fallback[Math.floor(Math.random() * fallback.length)];
      const clipUrl = pick?.url || null;
      const pokeSeq = (pokeSeqRef.current += 1);
      useAvatarStore.getState().triggerReaction(kind, text, clipUrl);
      if (clipUrl) playReaction(clipUrl);
      // Tier 3: the server's Ollama model writes a smarter in-character reply
      // in the background; when it arrives (and the user hasn't poked again)
      // it replaces the canned bubble and speaks its own cached voice clip.
      requestPokeReply(kind).then((reply) => {
        if (!reply || !reply.text) return;
        if (pokeSeqRef.current !== pokeSeq) return; // stale: a newer poke won
        const store = useAvatarStore.getState();
        store.triggerReaction(kind, reply.text, reply.url || null, {
          emotion: reply.emotion,
          source: "llm",
        });
        if (reply.url) playReaction(reply.url);
        else flutterReaction();
      });
    };

    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerleave", onLeave);
    el.addEventListener("pointerdown", onDown);
    el.addEventListener("pointerup", onUp);
    return () => {
      el.removeEventListener("pointermove", onMove);
      el.removeEventListener("pointerleave", onLeave);
      el.removeEventListener("pointerdown", onDown);
      el.removeEventListener("pointerup", onUp);
      el.style.cursor = "";
    };
  }, [camera, gl]);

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
    const shape = getMouthShape();
    const level = shape.level;

    const setExpression = (name, value) => {
      if (em.getExpression(name)) em.setValue(name, value);
    };

    // ---- mouth: lip-sync from the TTS audio stream ----
    // `open` is the mouth opening of the current 40 ms audio frame and
    // `round` its low/high band balance: high = rounded vowels (oh / ou),
    // low = spread vowels (ih / ee), in between = neutral (aa).
    const open = shape.open;
    const round = shape.round;
    const spread = clamp01((0.74 - round) / 0.14);
    const rounded = clamp01((round - 0.70) / 0.14);
    const mid = Math.max(0, 1 - spread - rounded);
    const alt = Math.floor(t * SYLLABLES_PER_SEC) % 2 === 0;
    const targets = {
      aa: open,
      ih: open * (alt ? 0.62 : 0.28) * (spread + 0.55 * mid),
      ee: open * (alt ? 0.28 : 0.58) * (spread + 0.45 * mid),
      oh: open * (alt ? 0.9 : 0.4) * rounded,
      ou: open * (alt ? 0.4 : 0.85) * rounded,
    };
    for (const name of MOUTH_NAMES) {
      const target = targets[name] || 0;
      const current = mouth[name] || 0;
      const next = damp(current, target, target > current ? 26 : 13, delta);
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

    // ---- poke reaction state ----
    const reaction = store.reaction;
    if (reaction && reaction.id !== pose.lastReactionId) {
      pose.lastReactionId = reaction.id;
      pose.reactKind = reaction.kind;
      pose.reactEmotion = reaction.emotion || "";
      pose.reactStart = t;
    }
    const reacting = Boolean(reaction) && t - pose.reactStart < REACTION_SEC;
    pose.reactW = damp(pose.reactW, reacting ? 1 : 0, reacting ? 12 : 3.5, delta);
    const reactAge = Math.max(0, t - pose.reactStart);

    // ---- emotion ----
    const wanted = store.emotion || "neutral";
    for (const name of EMOTIONS) {
      const target = name === wanted ? 1 : 0;
      const current = emotion[name] || 0;
      const next = damp(current, target, 6, delta);
      emotion[name] = next;
      setExpression(name, next);
    }

    // ---- poke reaction face: adds on top of the current mood ----
    // An LLM reply (tier 3) may carry its own mood tag; otherwise the zone's
    // default expression (REACT_EXPR) is used.
    const reactTargets = reacting
      ? REACT_EMOTIONS.includes(pose.reactEmotion)
        ? { [pose.reactEmotion]: 1 }
        : REACT_EXPR[pose.reactKind] || {}
      : {};
    for (const name of EMOTIONS) {
      const target = (reactTargets[name] || 0) * pose.reactW;
      rig.reactExpr[name] = damp(rig.reactExpr[name] || 0, target, 10, delta);
      if (rig.reactExpr[name] > 0.001) {
        setExpression(name, Math.min(1, (emotion[name] || 0) + rig.reactExpr[name]));
      }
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

    // ---- poke reaction body accent ----
    let reactNeckX = 0;
    let reactNeckY = 0;
    let reactNeckZ = 0;
    let reactChestX = 0;
    if (pose.reactW > 0.001) {
      const w = pose.reactW;
      if (pose.reactKind === "head") {
        // Startled jolt back + small wobble.
        reactNeckX -= 0.1 * w;
        reactNeckZ += 0.08 * w * Math.cos(reactAge * 14);
        reactChestX -= 0.04 * w;
      } else if (pose.reactKind === "face") {
        // Shy tilt + happy sway.
        reactNeckZ += 0.16 * w;
        reactNeckY += 0.06 * w;
        reactChestX -= 0.02 * w;
      } else {
        // Playful protest shake.
        reactChestX -= 0.07 * w;
        reactNeckX += 0.05 * w;
        reactNeckY += 0.05 * Math.sin(reactAge * 18) * w;
      }
      neckX += reactNeckX * sign;
      neckY += reactNeckY * sign;
      neckZ += reactNeckZ * sign;
      chestX += reactChestX * sign;
    }

    // ---- pointer look: eyes (VRM lookAt) + gentle head turn to the cursor ----
    const pointer = pointerRef.current;
    const lookAt =
      pointer.hover && pointer.hasLook ? pointer.lookPoint : state.camera.position;
    if (rig.lookTarget) rig.lookTarget.position.copy(lookAt);
    if (rig.headBone) {
      rig.headBone.getWorldPosition(tmpHead);
      tmpLook.copy(lookAt).sub(tmpHead);
      const flat = Math.hypot(tmpLook.x, tmpLook.z) || 1e-4;
      const yaw = THREE.MathUtils.clamp(Math.atan2(tmpLook.x, tmpLook.z), -0.42, 0.42);
      const pitch = THREE.MathUtils.clamp(
        Math.atan2(tmpLook.y, flat),
        -0.25,
        0.25
      );
      pose.lookW = damp(pose.lookW, pointer.hover ? 1 : 0.35, 4, delta);
      pose.lookYaw = damp(pose.lookYaw, yaw, 5, delta);
      pose.lookPitch = damp(pose.lookPitch, pitch, 5, delta);
      neckY += pose.lookYaw * pose.lookW * sign;
      neckX -= pose.lookPitch * pose.lookW * sign;
    }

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
  const lookTarget = new THREE.Object3D();
  if (vrm.lookAt) {
    vrm.lookAt.target = lookTarget;
    vrm.lookAt.autoUpdate = true;
  }
  return {
    vrm,
    sign: vrm.meta?.metaVersion === "0" ? -1 : 1,
    lookTarget,
    headBone: vrm.humanoid?.getNormalizedBoneNode("head") || null,
    mouth: { aa: 0, ih: 0, ee: 0, oh: 0, ou: 0 },
    emotion: { happy: 0, sad: 0, angry: 0, surprised: 0, relaxed: 0 },
    reactExpr: { happy: 0, sad: 0, angry: 0, surprised: 0, relaxed: 0 },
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
      reactW: 0,
      reactKind: "",
      reactEmotion: "",
      reactStart: -100,
      lastReactionId: "",
      lookW: 0.35,
      lookYaw: 0,
      lookPitch: 0,
    },
  };
}

function applyBone(vrm, name, x, y, z) {
  const bone = vrm.humanoid?.getNormalizedBoneNode(name);
  if (!bone) return;
  tmpEuler.set(x, y, z);
  bone.quaternion.setFromEuler(tmpEuler);
}
