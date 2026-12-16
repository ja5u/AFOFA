import { useEffect, useRef, useState } from "react";
import gsap from "gsap";
import * as THREE from "three";
import { getProductVisual } from "../../../shared/data/demoCatalog";
import { DEMO_PRODUCTS, type DecorationProduct } from "../../../shared/data/scrapedCatalog";

function createContainerTexture(product: DecorationProduct): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 256;
  const ctx = canvas.getContext("2d")!;
  const visual = getProductVisual(product.identity.name);

  // Base container paint
  ctx.fillStyle = visual.color;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle corrugated steel ribs
  for (let x = 0; x < canvas.width; x += 24) {
    ctx.fillStyle = "rgba(0, 0, 0, 0.14)";
    ctx.fillRect(x, 0, 7, canvas.height);
    ctx.fillStyle = "rgba(255, 255, 255, 0.08)";
    ctx.fillRect(x + 7, 0, 4, canvas.height);
  }

  // Structural corner frame border
  ctx.strokeStyle = "rgba(255, 255, 255, 0.35)";
  ctx.lineWidth = 10;
  ctx.strokeRect(5, 5, canvas.width - 10, canvas.height - 10);

  // Crisp center plaque so product names read sharply at any angle
  ctx.fillStyle = "rgba(15, 23, 42, 0.78)";
  ctx.beginPath();
  ctx.roundRect(36, 44, canvas.width - 72, canvas.height - 88, 20);
  ctx.fill();

  // Monogram square
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.roundRect(56, 74, 92, 92, 18);
  ctx.fill();

  ctx.fillStyle = visual.color;
  ctx.font = "800 42px Manrope, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(visual.monogram, 102, 122);

  // Product name + category
  ctx.textAlign = "left";
  ctx.fillStyle = "#ffffff";
  ctx.font = "800 38px Manrope, sans-serif";
  ctx.fillText(product.identity.name, 168, 104, 285);

  ctx.fillStyle = "#cbd5e1";
  ctx.font = "600 22px DM Sans, sans-serif";
  ctx.fillText(product.category.toUpperCase(), 168, 146, 285);

  // Bold Free Version / Free Trial indicator dot on top-right of plaque
  if (product.pricing.free_version) {
    ctx.fillStyle = "#10b981";
    ctx.beginPath();
    ctx.arc(canvas.width - 68, 72, 11, 0, Math.PI * 2);
    ctx.fill();
  }
  if (product.pricing.free_trial) {
    ctx.fillStyle = "#f97316";
    ctx.beginPath();
    ctx.arc(canvas.width - (product.pricing.free_version ? 98 : 68), 72, 11, 0, Math.PI * 2);
    ctx.fill();
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

function createHullMesh(): THREE.Group {
  const hullGroup = new THREE.Group();

  // Tapered cargo hull profile extruded vertically
  const shape = new THREE.Shape();
  shape.moveTo(-6.4, -1.65);
  shape.lineTo(4.0, -1.65);
  shape.quadraticCurveTo(6.3, -1.45, 7.6, 0);
  shape.quadraticCurveTo(6.3, 1.45, 4.0, 1.65);
  shape.lineTo(-6.4, 1.65);
  shape.quadraticCurveTo(-6.9, 1.45, -6.9, 0);
  shape.quadraticCurveTo(-6.9, -1.45, -6.4, -1.65);

  const lowerGeo = new THREE.ExtrudeGeometry(shape, {
    depth: 0.72,
    bevelEnabled: true,
    bevelThickness: 0.14,
    bevelSize: 0.12,
    bevelSegments: 2,
  });
  lowerGeo.rotateX(-Math.PI / 2);
  const redKeel = new THREE.Mesh(
    lowerGeo,
    new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.5, metalness: 0.15 }),
  );
  redKeel.position.y = -0.35;
  hullGroup.add(redKeel);

  const upperGeo = new THREE.ExtrudeGeometry(shape, {
    depth: 0.95,
    bevelEnabled: true,
    bevelThickness: 0.1,
    bevelSize: 0.1,
    bevelSegments: 2,
  });
  upperGeo.rotateX(-Math.PI / 2);
  const navyHull = new THREE.Mesh(
    upperGeo,
    new THREE.MeshStandardMaterial({ color: 0x042b52, roughness: 0.42, metalness: 0.25 }),
  );
  navyHull.position.y = 0.35;
  navyHull.castShadow = true;
  navyHull.receiveShadow = true;
  hullGroup.add(navyHull);

  // Deck platform
  const deckGeo = new THREE.BoxGeometry(11.4, 0.16, 3.0);
  const deckMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.75 });
  const deck = new THREE.Mesh(deckGeo, deckMat);
  deck.position.set(-0.5, 1.38, 0);
  deck.receiveShadow = true;
  hullGroup.add(deck);

  // Bow forecastle white trim
  const bowGeo = new THREE.BoxGeometry(1.6, 0.32, 2.2);
  const whiteTrim = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.4 });
  const bow = new THREE.Mesh(bowGeo, whiteTrim);
  bow.position.set(5.1, 1.48, 0);
  hullGroup.add(bow);

  // Stern bridge & superstructure
  const bridgeBase = new THREE.Mesh(new THREE.BoxGeometry(2.0, 2.2, 2.75), whiteTrim);
  bridgeBase.position.set(-5.3, 2.45, 0);
  bridgeBase.castShadow = true;
  hullGroup.add(bridgeBase);

  const bridgeTop = new THREE.Mesh(new THREE.BoxGeometry(1.5, 1.0, 3.15), whiteTrim);
  bridgeTop.position.set(-5.25, 3.85, 0);
  bridgeTop.castShadow = true;
  hullGroup.add(bridgeTop);

  // Glass bridge windows
  const glassMat = new THREE.MeshStandardMaterial({
    color: 0x1e293b,
    roughness: 0.15,
    metalness: 0.75,
  });
  const glassStrip = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.42, 2.85), glassMat);
  glassStrip.position.set(-4.48, 3.92, 0);
  hullGroup.add(glassStrip);

  // Funnel / smokestack
  const funnel = new THREE.Mesh(
    new THREE.CylinderGeometry(0.32, 0.4, 1.25, 14),
    new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.35 }),
  );
  funnel.position.set(-5.8, 4.4, 0);
  hullGroup.add(funnel);

  const funnelTip = new THREE.Mesh(
    new THREE.CylinderGeometry(0.33, 0.33, 0.22, 14),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5 }),
  );
  funnelTip.position.set(-5.8, 5.02, 0);
  hullGroup.add(funnelTip);

  // Mast + beacon light
  const mast = new THREE.Mesh(
    new THREE.CylinderGeometry(0.05, 0.08, 1.4, 8),
    new THREE.MeshStandardMaterial({ color: 0xcbd5e1 }),
  );
  mast.position.set(-4.9, 4.95, 0);
  hullGroup.add(mast);

  const beacon = new THREE.Mesh(
    new THREE.SphereGeometry(0.11, 12, 12),
    new THREE.MeshBasicMaterial({ color: 0x10b981 }),
  );
  beacon.position.set(-4.9, 5.68, 0);
  hullGroup.add(beacon);

  return hullGroup;
}

export function ProductContainerShipCanvas() {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const [webglFailed, setWebglFailed] = useState(false);

  useEffect(() => {
    const container = hostRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      setWebglFailed(true);
      return;
    }

    const width = container.clientWidth || 640;
    const height = container.clientHeight || 560;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0xeff6ff, 0.016);

    const aspect = width / Math.max(1, height);
    const computeCamZ = (asp: number) => Math.max(18.2, 24.8 / Math.max(0.75, asp));
    const baseCamPos = { x: 2.8, y: 5.5, z: computeCamZ(aspect) };

    const camera = new THREE.PerspectiveCamera(42, aspect, 0.1, 160);
    camera.position.set(baseCamPos.x, baseCamPos.y, baseCamPos.z);
    camera.lookAt(0, 1.8, 0);

    // Lighting
    const hemiLight = new THREE.HemisphereLight(0xffffff, 0x93c5fd, 1.15);
    scene.add(hemiLight);

    const sunLight = new THREE.DirectionalLight(0xfffbeb, 1.55);
    sunLight.position.set(10, 16, 10);
    sunLight.castShadow = true;
    sunLight.shadow.mapSize.set(1024, 1024);
    scene.add(sunLight);

    const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.65);
    rimLight.position.set(-10, 5, -8);
    scene.add(rimLight);

    // Animated ocean waves
    const oceanGeo = new THREE.PlaneGeometry(110, 64, 60, 38);
    oceanGeo.rotateX(-Math.PI / 2);
    const oceanMat = new THREE.MeshStandardMaterial({
      color: 0x0284c7,
      roughness: 0.25,
      metalness: 0.22,
      flatShading: true,
    });
    const ocean = new THREE.Mesh(oceanGeo, oceanMat);
    ocean.position.y = -0.18;
    ocean.receiveShadow = true;
    scene.add(ocean);
    const baseOceanPositions = Float32Array.from(oceanGeo.attributes.position.array);

    // Ship group + Hull
    const shipGroup = new THREE.Group();
    const hull = createHullMesh();
    shipGroup.add(hull);

    // White foam wake rings behind stern
    const wakeRings: THREE.Mesh[] = [];
    const wakeMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.45,
    });
    for (let i = 0; i < 4; i++) {
      const wake = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.04, 1.6 - i * 0.22), wakeMat);
      wake.position.set(-7.6 - i * 1.45, 0.04, 0);
      shipGroup.add(wake);
      wakeRings.push(wake);
    }

    // Smoke puffs rising from funnel
    const smokePuffs: THREE.Mesh[] = [];
    const smokeGeo = new THREE.SphereGeometry(0.24, 10, 10);
    for (let i = 0; i < 4; i++) {
      const smoke = new THREE.Mesh(
        smokeGeo,
        new THREE.MeshStandardMaterial({
          color: 0xe2e8f0,
          transparent: true,
          opacity: 0.55,
          roughness: 1,
        }),
      );
      smoke.position.set(-5.8, 5.3 + i * 0.5, 0);
      shipGroup.add(smoke);
      smokePuffs.push(smoke);
    }

    // Product cargo containers stacked cleanly across 3 bays x 2 lanes x 2 tiers
    const textures: THREE.CanvasTexture[] = [];
    const containerGeos: THREE.BoxGeometry[] = [];
    const containerMats: THREE.Material[] = [];
    const cargoMeshes: THREE.Mesh[] = [];

    const cargoProducts = DEMO_PRODUCTS.slice(0, 11);
    const colXs = [2.8, 0.65, -1.5, -3.55];
    const laneZs = [-0.72, 0.72];

    cargoProducts.forEach((product, idx) => {
      const tex = createContainerTexture(product);
      textures.push(tex);

      const boxW = 1.95;
      const boxH = 0.86;
      const boxD = 1.12;
      const geo = new THREE.BoxGeometry(boxW, boxH, boxD);
      containerGeos.push(geo);

      const visual = getProductVisual(product.identity.name);
      const endMat = new THREE.MeshStandardMaterial({
        color: visual.color,
        roughness: 0.45,
        metalness: 0.18,
      });
      const sideMat = new THREE.MeshStandardMaterial({
        map: tex,
        roughness: 0.35,
        metalness: 0.12,
      });
      const topMat = new THREE.MeshStandardMaterial({
        color: visual.color,
        roughness: 0.5,
      });

      const materials = [endMat, endMat, topMat, topMat, sideMat, sideMat];
      containerMats.push(...materials);

      const mesh = new THREE.Mesh(geo, materials);
      const stackIdx = Math.floor(idx / 8); // tier 0 (bottom 8) or tier 1 (top 3)
      const slotInTier = idx % 8;
      const col = slotInTier % 4;
      const lane = Math.floor(slotInTier / 4);

      const targetX = colXs[col];
      const targetY = 1.88 + stackIdx * (boxH + 0.04);
      const targetZ = stackIdx === 0 ? laneZs[lane] : (col - 1) * 0.05;

      mesh.position.set(targetX, targetY, targetZ);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData = { product, baseY: targetY };

      shipGroup.add(mesh);
      cargoMeshes.push(mesh);
    });

    scene.add(shipGroup);

    // Camera parallax from pointer movement
    const onPointerMove = (e: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      const nx = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1;
      const ny = -((e.clientY - rect.top) / Math.max(1, rect.height)) * 2 + 1;

      gsap.to(camera.position, {
        x: baseCamPos.x + nx * 0.85,
        y: baseCamPos.y + ny * 0.45,
        duration: 0.7,
        ease: "power2.out",
        overwrite: "auto",
      });
    };

    const onPointerLeave = () => {
      gsap.to(camera.position, {
        x: baseCamPos.x,
        y: baseCamPos.y,
        duration: 0.9,
        ease: "power2.out",
      });
    };

    renderer.domElement.addEventListener("pointermove", onPointerMove);
    renderer.domElement.addEventListener("pointerleave", onPointerLeave);

    // GSAP ship sail-in + staggered container crane drop + smoke loop
    const gsapCtx = gsap.context(() => {
      const tl = gsap.timeline();
      tl.fromTo(
        shipGroup.position,
        { x: -13.5, y: -0.25 },
        { x: -0.35, y: 0, duration: 1.75, ease: "power3.out" },
      );

      cargoMeshes.forEach((mesh, idx) => {
        const destY = mesh.userData.baseY as number;
        mesh.position.y = destY + 4.8;
        tl.to(
          mesh.position,
          {
            y: destY,
            duration: 0.72,
            ease: "bounce.out",
          },
          0.45 + idx * 0.06,
        );
      });

      // Gentle cruising bob on ship pitch & roll
      gsap.to(shipGroup.rotation, {
        z: 0.028,
        duration: 2.4,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });
      gsap.to(shipGroup.rotation, {
        x: 0.022,
        duration: 3.1,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });

      smokePuffs.forEach((puff, idx) => {
        gsap.fromTo(
          puff.position,
          { x: -5.8, y: 5.2, z: 0 },
          {
            x: -8.1,
            y: 7.4,
            z: (idx % 2 === 0 ? 1 : -1) * 0.3,
            duration: 2.4,
            delay: idx * 0.6,
            repeat: -1,
            ease: "power1.out",
          },
        );
        gsap.fromTo(
          puff.scale,
          { x: 0.55, y: 0.55, z: 0.55 },
          {
            x: 1.85,
            y: 1.85,
            z: 1.85,
            duration: 2.4,
            delay: idx * 0.6,
            repeat: -1,
            ease: "power1.out",
          },
        );
      });
    });

    const handleResize = () => {
      if (!container) return;
      const w = container.clientWidth || 640;
      const h = container.clientHeight || 560;
      const nextAspect = w / Math.max(1, h);
      baseCamPos.z = computeCamZ(nextAspect);
      camera.aspect = nextAspect;
      camera.position.z = baseCamPos.z;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    const ro = new ResizeObserver(handleResize);
    ro.observe(container);

    let rafId = 0;
    const clock = new THREE.Clock();

    const animate = () => {
      rafId = window.requestAnimationFrame(animate);
      const t = clock.getElapsedTime();

      // Wave motion across ocean vertices
      const posAttr = oceanGeo.attributes.position as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      for (let i = 0; i < arr.length; i += 3) {
        const bx = baseOceanPositions[i];
        const bz = baseOceanPositions[i + 2];
        arr[i + 1] =
          Math.sin(bx * 0.45 + t * 2.1) * 0.16 +
          Math.cos(bz * 0.55 + t * 1.4) * 0.11;
      }
      posAttr.needsUpdate = true;

      // Subtle stern wake shimmer
      wakeRings.forEach((wake, idx) => {
        wake.scale.x = 0.9 + Math.sin(t * 3.5 + idx) * 0.14;
      });

      // Vertical wave ride
      shipGroup.position.y = Math.sin(t * 1.65) * 0.09;

      camera.lookAt(0, 1.8, 0);
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      window.cancelAnimationFrame(rafId);
      ro.disconnect();
      renderer.domElement.removeEventListener("pointermove", onPointerMove);
      renderer.domElement.removeEventListener("pointerleave", onPointerLeave);
      gsapCtx.revert();
      textures.forEach((t) => t.dispose());
      containerGeos.forEach((g) => g.dispose());
      containerMats.forEach((m) => m.dispose());
      oceanGeo.dispose();
      oceanMat.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  if (webglFailed) {
    return (
      <div className="ship-fallback-card">
        <span className="panel-label">PRODUCT CARGO VESSEL</span>
        <h2>1,001+ SaaS products aboard</h2>
        <p className="muted-copy">
          Sign in on the right to explore Note-Taking, AB Testing, and 360 Feedback graphs.
        </p>
      </div>
    );
  }

  return (
    <div className="ship-stage-wrap">
      <div ref={hostRef} className="ship-three-canvas" aria-label="3D cargo ship carrying product containers" />
    </div>
  );
}
