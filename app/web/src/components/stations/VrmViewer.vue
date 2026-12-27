<template>
  <div class="vrm-wrap">
    <canvas ref="canvasRef" class="vrm-canvas"></canvas>
    <p v-if="error" class="muted" style="font-size: 12px">{{ error }}</p>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";

const props = defineProps<{ src: string }>();

const canvasRef = ref<HTMLCanvasElement | null>(null);
const error = ref("");
let renderer: THREE.WebGLRenderer | null = null;
let scene: THREE.Scene | null = null;
let camera: THREE.PerspectiveCamera | null = null;
let current: { vrm?: { scene: THREE.Object3D; update?: (delta: number) => void } } | null = null;
let frame = 0;
let clock: THREE.Clock | null = null;
let resizeHandler: (() => void) | null = null;

function disposeCurrent() {
  if (!current) return;
  try {
    scene?.remove(current.vrm!.scene);
    VRMUtils.removeUnnecessaryVertices(current.vrm!.scene);
    VRMUtils.removeUnnecessaryJoints(current.vrm!.scene);
  } catch {
    /* 释放失败不影响重新加载 */
  }
  current = null;
}

async function loadModel(src: string) {
  if (!src || !scene || !camera || !renderer) return;
  error.value = "";
  disposeCurrent();
  try {
    const loader = new GLTFLoader();
    loader.register((parser: any) => new VRMLoaderPlugin(parser));
    const gltf = await loader.loadAsync(src);
    const vrm = (gltf as unknown as { userData: { vrm?: any } }).userData.vrm;
    if (!vrm) {
      error.value = "这个文件不是 VRM 角色模型，无法用 three-vrm 预览。";
      return;
    }
    VRMUtils.removeUnnecessaryVertices(gltf.scene);
    VRMUtils.removeUnnecessaryJoints(gltf.scene);
    vrm.scene.traverse((obj: THREE.Object3D) => {
      obj.frustumCulled = false;
    });
    scene.add(vrm.scene);
    current = { vrm };
    const box = new THREE.Box3().setFromObject(vrm.scene);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    if (size.y === undefined || center.y === undefined) return;
    const dist = Math.max(size.y, 0.6) * 1.35;
    camera.position.set(center.x, center.y + size.y * 0.12, center.z + dist);
    camera.lookAt(center.x, center.y, center.z);
  } catch (err) {
    error.value = err instanceof Error ? err.message : "VRM 没有加载成功";
  }
}

function animate() {
  frame = requestAnimationFrame(animate);
  const delta = clock ? clock.getDelta() : 0;
  if (current?.vrm?.update) current.vrm.update(delta);
  if (current?.vrm && scene) current.vrm.scene.rotation.y += delta * 0.35;
  if (renderer && scene && camera) renderer.render(scene, camera);
}

onMounted(() => {
  const canvas = canvasRef.value;
  if (!canvas) return;
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  scene = new THREE.Scene();
  scene.add(new THREE.AmbientLight(0xffffff, 0.85));
  const light = new THREE.DirectionalLight(0xffffff, 1.4);
  light.position.set(1, 2, 2);
  scene.add(light);
  camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);
  clock = new THREE.Clock();
  resizeHandler = () => {
    if (!renderer || !camera || !canvas) return;
    const w = canvas.clientWidth || 640;
    const h = canvas.clientHeight || 360;
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(1, h);
    camera.updateProjectionMatrix();
  };
  resizeHandler();
  window.addEventListener("resize", resizeHandler);
  animate();
  void loadModel(props.src);
});

watch(
  () => props.src,
  (value) => {
    if (value) void loadModel(value);
  },
);

onBeforeUnmount(() => {
  cancelAnimationFrame(frame);
  if (resizeHandler) window.removeEventListener("resize", resizeHandler);
  disposeCurrent();
  renderer?.dispose();
});
</script>

<style scoped>
.vrm-wrap {
  width: 100%;
  height: 360px;
  border-radius: 12px;
  background: #f4f1ea;
  overflow: hidden;
  position: relative;
}
.vrm-canvas {
  width: 100%;
  height: 100%;
  display: block;
}
</style>
