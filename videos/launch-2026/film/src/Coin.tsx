// The engraved coin: a port of the landing page coin, driven only by props (pure function of the frame).
import { useThree } from "@react-three/fiber";
import { useMemo } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { SANS } from "./fonts";

const MARK = [
  "M11.75 11.75H57.2812V20.5625H66.0938V27.9062H27.9062V52.875H19.0938V61.6875H11.75V11.75Z",
  "M61.6875 11.75H82.25V57.2812H73.4375V66.0938H66.0938V32.3125H70.5V16.1562H61.6875V11.75Z",
  "M82.25 61.6875V82.25H11.75V66.0938H23.5V57.2812H27.9062V66.0938H61.6875V70.5H77.8438V61.6875H82.25Z",
];
const S = 2048, CX = S / 2, K = S / 1024; // 2x the landing texture: macro shots stay sharp

function guilloche(g: CanvasRenderingContext2D) {
  g.lineWidth = 1.5 * K;
  for (let k = 0; k < 64; k++) {
    g.beginPath();
    for (let t = 0; t <= 6.3; t += 0.006) {
      const r = K * (270 + 30 * Math.sin(12 * t + k * 0.098) + 16 * Math.cos(5 * t - k * 0.2));
      const x = CX + r * Math.cos(t), y = CX + r * Math.sin(t);
      t ? g.lineTo(x, y) : g.moveTo(x, y);
    }
    g.strokeStyle = `rgba(90,90,96,${0.26 + 0.16 * (k % 2)})`;
    g.stroke();
  }
  for (let k = 0; k < 36; k++) {
    g.beginPath();
    for (let t = 0; t <= 6.3; t += 0.006) {
      const r = K * (135 + 20 * Math.sin(8 * t + k * 0.175));
      const x = CX + r * Math.cos(t), y = CX + r * Math.sin(t);
      t ? g.lineTo(x, y) : g.moveTo(x, y);
    }
    g.strokeStyle = "rgba(70,70,80,.28)";
    g.stroke();
  }
}

function ringText(g: CanvasRenderingContext2D, R: number, text: string, size: number, reveal: number) {
  g.font = `600 ${size}px "${SANS}"`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  const chars = [...text];
  const total = chars.reduce((w, ch) => w + g.measureText(ch).width + size * 0.18, 0);
  let a = -Math.PI / 2 - total / R / 2;
  chars.forEach((ch, i) => {
    const cw = g.measureText(ch).width + size * 0.18;
    a += cw / 2 / R;
    const v = Math.min(1, Math.max(0, reveal * chars.length - i)); // engrave char by char
    if (v > 0) {
      g.save();
      g.globalAlpha = v;
      g.translate(CX + R * Math.cos(a), CX + R * Math.sin(a));
      g.rotate(a + Math.PI / 2);
      g.fillText(ch, 0, 0);
      g.restore();
    }
    a += cw / 2 / R;
  });
}

function drawFace(g: CanvasRenderingContext2D, rim: string, reveal: number, blank: number) {
  g.fillStyle = "#d9d6e6";
  g.fillRect(0, 0, S, S);
  // a raw blank first: the guilloche and marks fade in with (1 - blank)
  g.globalAlpha = 1 - blank;
  guilloche(g);
  g.globalAlpha = 1;
  g.beginPath(); g.arc(CX, CX, 486 * K, 0, 6.3); g.lineWidth = 30 * K; g.strokeStyle = "#f6f6f8"; g.stroke();
  g.globalAlpha = 1 - blank;
  g.beginPath(); g.arc(CX, CX, 440 * K, 0, 6.3); g.lineWidth = 2.5 * K; g.strokeStyle = "#8a8a92"; g.stroke();
  g.beginPath(); g.arc(CX, CX, 338 * K, 0, 6.3); g.lineWidth = 2 * K; g.strokeStyle = "#8a8a92"; g.stroke();
  g.fillStyle = "#fbfaff";
  ringText(g, 390 * K, rim, 34 * K, reveal);
  g.beginPath(); g.arc(CX, CX, 96 * K, 0, 6.3); g.fillStyle = "#f2f2f5"; g.fill();
  g.lineWidth = 3 * K; g.strokeStyle = "#8a8a92"; g.stroke();
  g.save(); g.translate(CX, CX); g.scale(1.75 * K, 1.75 * K); g.translate(-47, -47);
  g.fillStyle = "#5d5874";
  MARK.forEach((d) => g.fill(new Path2D(d)));
  g.restore();
  g.globalAlpha = 1;
}

export type CoinProps = {
  rim: string;
  reveal: number; // 0..1 rim engraving
  blank: number; // 1 = raw blank, 0 = fully minted
  pos: [number, number, number];
  rot: [number, number, number];
  scale: number;
  sweep: number; // -1..1 light sweep position
  glow: number; // strike flash 0..1
  open: number; // 0 closed .. 1 split into its sleeves
  nudge: number; // the Treasury wedge drifting out of its band
};

export const Coin: React.FC<CoinProps> = (p) => {
  const { gl, scene } = useThree();
  useMemo(() => {
    gl.toneMapping = THREE.ACESFilmicToneMapping;
    gl.toneMappingExposure = 0.82;
    gl.outputColorSpace = THREE.SRGBColorSpace;
    const pm = new THREE.PMREMGenerator(gl);
    scene.environment = pm.fromScene(new RoomEnvironment(), 0.03).texture;
  }, [gl, scene]);

  const face = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = c.height = S;
    const tex = new THREE.CanvasTexture(c);
    tex.anisotropy = 16;
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.center.set(0.5, 0.5);
    tex.rotation = Math.PI / 2; // cylinder caps map a quarter-turn off
    return { c, g: c.getContext("2d")!, tex };
  }, []);

  // draw during render (not in an effect): the frame must be complete when Remotion captures it
  useMemo(() => {
    drawFace(face.g, p.rim, p.reveal, p.blank);
    face.tex.needsUpdate = true;
  }, [face, p.rim, p.reveal, p.blank]);

  const mats = useMemo(() => {
    const tint = new THREE.Color("#BBB0EF");
    const edgeC = document.createElement("canvas");
    edgeC.width = 2048; edgeC.height = 32;
    const g = edgeC.getContext("2d")!;
    for (let x = 0; x < 2048; x += 8) { g.fillStyle = "#fff"; g.fillRect(x, 0, 4, 32); g.fillStyle = "#666"; g.fillRect(x + 4, 0, 4, 32); }
    const edgeT = new THREE.CanvasTexture(edgeC);
    edgeT.wrapS = THREE.RepeatWrapping; edgeT.repeat.set(3, 1);
    const faceM = new THREE.MeshPhysicalMaterial({ color: tint, map: face.tex, bumpMap: face.tex, bumpScale: 2.6, metalness: 0.82, roughness: 0.36, envMapIntensity: 0.62, clearcoat: 0.6, clearcoatRoughness: 0.2, iridescence: 0.3, iridescenceIOR: 1.4 });
    const edgeM = new THREE.MeshPhysicalMaterial({ color: tint, metalness: 0.85, roughness: 0.34, bumpMap: edgeT, bumpScale: 1.5, side: THREE.DoubleSide, envMapIntensity: 0.62 });
    return { faceM, edgeM };
  }, [face]);

  // light sweep: a narrow, bright key that travels across the face
  const sweepX = p.sweep * 9;
  const o = p.open;
  return (
    <>
      <hemisphereLight args={[0xffffff, 0xb9aef0, 0.8]} />
      <directionalLight color={0xf1edff} intensity={0.75} position={[0, 1, 10]} />
      <directionalLight color={0xffffff} intensity={3.1} position={[-9, 7, 3.5]} />
      <directionalLight color={0xd2c8ff} intensity={1.4} position={[6, -2, -4]} />
      <pointLight color={0xffffff} intensity={38 * Math.max(0, 1 - Math.abs(p.sweep))} position={[sweepX, 2.5, 3]} distance={14} />
      <pointLight color={0xe9e3ff} intensity={400 * p.glow} position={[0, 0, 3]} distance={10} />
      <group position={p.pos} rotation={p.rot} scale={p.scale}>
        {WEDGES.map((w, i) => (
          <Wedge key={i} {...w} open={p.open} nudge={i === 1 ? p.nudge : 0} face={mats.faceM} edge={mats.edgeM} />
        ))}
      </group>
    </>
  );
};

// The coin is three wedges (the basket's sleeves: cash 60 / Treasuries 25 / lending 15). Closed, they are one coin.
const SPLITS = [0.6, 0.25, 0.15];
const WEDGES = (() => {
  let t = Math.PI; // cylinder-local angle where the first wedge starts
  return SPLITS.map((s) => { const w = { t0: t, len: s * Math.PI * 2 }; t += w.len; return w; });
})();
const Wedge: React.FC<{ t0: number; len: number; open: number; nudge: number; face: THREE.Material; edge: THREE.Material }> = ({ t0, len, open, nudge, face, edge }) => {
  // cylinder-local (r sinθ, h, r cosθ) -> group (r sinθ, -r cosθ, h) after the +90° x-rotation; so α = θ - π/2
  const mid = t0 + len / 2 - Math.PI / 2;
  const out = open * 0.42 + nudge * 0.35;
  const z = open * 0.12;
  return (
    <group position={[Math.cos(mid) * out, Math.sin(mid) * out, z]}>
      <group rotation={[Math.PI / 2, 0, 0]}>
        <mesh material={[edge, face, face]}>
          <cylinderGeometry args={[1, 1, 0.16, 160, 1, false, t0, len]} />
        </mesh>
        {[t0, t0 + len].map((th) => (
          <mesh key={th} material={edge} position={[Math.sin(th) * 0.5, 0, Math.cos(th) * 0.5]} rotation={[0, th - Math.PI / 2, 0]}>
            <planeGeometry args={[1, 0.16]} />
          </mesh>
        ))}
      </group>
      {[0.08, -0.08].map((zz) => (
        <mesh key={zz} material={edge} position={[0, 0, zz]} rotation={[0, 0, t0 - Math.PI / 2]}>
          <torusGeometry args={[0.985, 0.028, 16, 120, len]} />
        </mesh>
      ))}
    </group>
  );
};
