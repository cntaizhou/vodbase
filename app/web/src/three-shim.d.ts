declare module "three" {
  export class WebGLRenderer {
    constructor(options?: any);
    setPixelRatio(value: number): void;
    setSize(width: number, height: number, updateStyle?: boolean): void;
    render(scene: any, camera: any): void;
    dispose(): void;
  }
  export class Scene {
    add(obj: any): void;
    remove(obj: any): void;
  }
  export class PerspectiveCamera {
    constructor(fov?: number, aspect?: number, near?: number, far?: number);
    position: { set(x: number, y: number, z: number): void };
    aspect: number;
    lookAt(x: any, y?: any, z?: any): void;
    updateProjectionMatrix(): void;
  }
  export class Object3D {
    traverse(fn: (obj: any) => void): void;
    rotation: { x: number; y: number; z: number };
    frustumCulled: boolean;
  }
  export class Clock {
    getDelta(): number;
  }
  export class Box3 {
    setFromObject(obj: any): Box3;
    getSize(target: any): any;
    getCenter(target: any): any;
  }
  export class Vector3 {
    constructor(x?: number, y?: number, z?: number);
    x: number;
    y: number;
    z: number;
  }
  export class AmbientLight {
    constructor(color?: any, intensity?: number);
  }
  export class DirectionalLight {
    constructor(color?: any, intensity?: number);
    position: { set(x: number, y: number, z: number): void };
  }
}
declare module "three/examples/jsm/loaders/GLTFLoader.js" {
  export class GLTFLoader {
    register(fn: (parser: any) => any): void;
    loadAsync(src: string): Promise<any>;
  }
}
