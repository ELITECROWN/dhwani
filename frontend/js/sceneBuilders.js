/**
 * Procedural textures & Three.js 3D mesh builders for Dhwani's
 * Indian street-to-clinic simulation environment.
 */

import * as THREE from "../vendor/three/three.module.js";

function createCanvasTex(w, h, drawFn, repeatX = 1, repeatY = 1) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  drawFn(ctx, w, h);
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeatX, repeatY);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeAsphaltTexture() {
  return createCanvasTex(
    256,
    256,
    (ctx, w, h) => {
      ctx.fillStyle = "#2b2f36";
      ctx.fillRect(0, 0, w, h);
      for (let i = 0; i < 1600; i++) {
        const x = (i * 73) % w;
        const y = (i * 139) % h;
        const v = 36 + (i % 24);
        ctx.fillStyle = `rgb(${v},${v + 2},${v + 5})`;
        ctx.fillRect(x, y, 2, 2);
      }
      // Dashed centre lane marking near right edge of road
      ctx.fillStyle = "#e2e8f0";
      ctx.fillRect(w * 0.48, 16, 10, 96);
    },
    1,
    18
  );
}

function makeSidewalkTexture() {
  return createCanvasTex(
    256,
    256,
    (ctx, w, h) => {
      ctx.fillStyle = "#9aa0a8";
      ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = "#7a8088";
      ctx.lineWidth = 3;
      for (let x = 0; x <= w; x += 64) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
      }
      for (let y = 0; y <= h; y += 64) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }
      for (let i = 0; i < 650; i++) {
        ctx.fillStyle = i % 2 ? "rgba(255,255,255,0.06)" : "rgba(0,0,0,0.06)";
        ctx.fillRect((i * 53) % w, (i * 97) % h, 3, 3);
      }
    },
    2,
    30
  );
}

function makeTactileTileTexture() {
  return createCanvasTex(
    128,
    128,
    (ctx, w, h) => {
      ctx.fillStyle = "#e59a10";
      ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = "#f7bc38";
      for (let x = 14; x < w; x += 26) {
        ctx.fillRect(x, 0, 12, h);
      }
      ctx.strokeStyle = "#b87408";
      ctx.lineWidth = 3;
      ctx.strokeRect(1, 1, w - 2, h - 2);
    },
    1,
    95
  );
}

function makeSignboardTexture() {
  return createCanvasTex(1024, 256, (ctx, w, h) => {
    ctx.fillStyle = "#0e5a3a";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#e6f4ea";
    ctx.lineWidth = 10;
    ctx.strokeRect(14, 14, w - 28, h - 28);

    // Medical Cross Emblem
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(72, 66, 36, 124);
    ctx.fillRect(28, 110, 124, 36);

    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 62px 'Segoe UI', sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("आशा क्लिनिक", 184, 114);

    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 54px 'Segoe UI', sans-serif";
    ctx.fillText("ASHA CLINIC", 184, 178);

    ctx.fillStyle = "#d1fae5";
    ctx.font = "600 26px 'Segoe UI', sans-serif";
    ctx.fillText("PRIMARY HEALTH & EYE CARE · ENTRANCE", 184, 218);
  });
}

function makeWoodDoorTexture() {
  return createCanvasTex(256, 512, (ctx, w, h) => {
    ctx.fillStyle = "#6e4629";
    ctx.fillRect(0, 0, w, h);
    for (let x = 0; x < w; x += 6) {
      ctx.fillStyle = x % 12 === 0 ? "rgba(40,22,10,0.16)" : "rgba(180,120,75,0.08)";
      ctx.fillRect(x, 0, 3, h);
    }
    ctx.strokeStyle = "#472b16";
    ctx.lineWidth = 8;
    ctx.strokeRect(24, 28, w - 48, 190);
    ctx.strokeRect(24, 258, w - 48, 220);
  });
}

export function buildStreetEnvironment(scene) {
  // Atmospheric sky & lighting
  scene.background = new THREE.Color("#7fb3d5");
  scene.fog = new THREE.FogExp2("#9dc3db", 0.011);

  const hemi = new THREE.HemisphereLight("#e8f4fc", "#5c5346", 0.85);
  hemi.position.set(0, 30, 0);
  scene.add(hemi);

  const sun = new THREE.DirectionalLight("#fff7e6", 1.45);
  sun.position.set(-18, 28, 22);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.near = 2;
  sun.shadow.camera.far = 110;
  sun.shadow.camera.left = -25;
  sun.shadow.camera.right = 25;
  sun.shadow.camera.top = 60;
  sun.shadow.camera.bottom = -15;
  sun.shadow.bias = -0.0005;
  scene.add(sun);

  // Base terrain plane
  const terrain = new THREE.Mesh(
    new THREE.PlaneGeometry(140, 140),
    new THREE.MeshStandardMaterial({ color: "#4e5648", roughness: 0.95 })
  );
  terrain.rotation.x = -Math.PI / 2;
  terrain.position.set(0, -0.02, 26);
  terrain.receiveShadow = true;
  scene.add(terrain);

  // Asphalt road along left side
  const road = new THREE.Mesh(
    new THREE.PlaneGeometry(8.5, 92),
    new THREE.MeshStandardMaterial({ map: makeAsphaltTexture(), roughness: 0.9 })
  );
  road.rotation.x = -Math.PI / 2;
  road.position.set(-5.9, 0.0, 28);
  road.receiveShadow = true;
  scene.add(road);

  // Raised concrete footpath (x: -1.65 to +1.85)
  const sidewalk = new THREE.Mesh(
    new THREE.BoxGeometry(3.5, 0.14, 90),
    new THREE.MeshStandardMaterial({ map: makeSidewalkTexture(), roughness: 0.85 })
  );
  sidewalk.position.set(0.1, 0.07, 28);
  sidewalk.receiveShadow = true;
  scene.add(sidewalk);

  // Painted kerb edge
  const kerbMat = new THREE.MeshStandardMaterial({ color: "#d6d3d1", roughness: 0.8 });
  const kerbDark = new THREE.MeshStandardMaterial({ color: "#334155", roughness: 0.8 });
  for (let z = -6; z < 66; z += 1.6) {
    const seg = new THREE.Mesh(
      new THREE.BoxGeometry(0.16, 0.15, 1.56),
      Math.floor(z / 1.6) % 2 === 0 ? kerbMat : kerbDark
    );
    seg.position.set(-1.65, 0.075, z);
    seg.receiveShadow = true;
    seg.castShadow = true;
    scene.add(seg);
  }

  // Yellow tactile paving strip guiding down the center of the footpath
  const tactile = new THREE.Mesh(
    new THREE.BoxGeometry(0.42, 0.015, 58),
    new THREE.MeshStandardMaterial({ map: makeTactileTileTexture(), roughness: 0.65 })
  );
  tactile.position.set(0.0, 0.145, 29.5);
  tactile.receiveShadow = true;
  scene.add(tactile);

  // Compound wall along right boundary of footpath
  const wallMat = new THREE.MeshStandardMaterial({ color: "#dfd5c3", roughness: 0.9 });
  const trimMat = new THREE.MeshStandardMaterial({ color: "#b45309", roughness: 0.8 });
  const compoundWall = new THREE.Mesh(new THREE.BoxGeometry(0.32, 1.55, 62), wallMat);
  compoundWall.position.set(1.95, 0.78, 33);
  compoundWall.castShadow = true;
  compoundWall.receiveShadow = true;
  scene.add(compoundWall);

  const wallCoping = new THREE.Mesh(new THREE.BoxGeometry(0.4, 0.1, 62), trimMat);
  wallCoping.position.set(1.95, 1.6, 33);
  scene.add(wallCoping);

  // Neighbouring Indian residential/shop buildings behind compound wall
  const shopColors = ["#e8d8c4", "#d7e3d4", "#ead2c8", "#dce1eb"];
  for (let i = 0; i < 6; i++) {
    const zPos = 8 + i * 9.5;
    const h = 4.6 + (i % 2) * 1.6;
    const bldg = new THREE.Mesh(
      new THREE.BoxGeometry(6.5, h, 7.6),
      new THREE.MeshStandardMaterial({ color: shopColors[i % shopColors.length], roughness: 0.88 })
    );
    bldg.position.set(5.4, h / 2, zPos);
    bldg.castShadow = true;
    bldg.receiveShadow = true;
    scene.add(bldg);

    // Shop awning overhang
    const awning = new THREE.Mesh(
      new THREE.BoxGeometry(1.4, 0.12, 5.2),
      new THREE.MeshStandardMaterial({ color: i % 2 === 0 ? "#0f766e" : "#c2410c", roughness: 0.7 })
    );
    awning.position.set(2.2, 2.7, zPos);
    awning.rotation.z = 0.22;
    awning.castShadow = true;
    scene.add(awning);
  }

  // Opposite-side houses across the road for natural street canyon depth
  for (let i = 0; i < 5; i++) {
    const zPos = 4 + i * 12;
    const h = 5.2 + (i % 3) * 1.4;
    const opp = new THREE.Mesh(
      new THREE.BoxGeometry(7.0, h, 9.0),
      new THREE.MeshStandardMaterial({ color: "#cbd5e1", roughness: 0.9 })
    );
    opp.position.set(-14.2, h / 2, zPos);
    scene.add(opp);
  }

  // Roadside trees & streetlights along the kerb
  const trunkMat = new THREE.MeshStandardMaterial({ color: "#5c4033", roughness: 0.95 });
  const leafMat1 = new THREE.MeshStandardMaterial({ color: "#2d6a4f", roughness: 0.85 });
  const leafMat2 = new THREE.MeshStandardMaterial({ color: "#40916c", roughness: 0.85 });
  const poleMat = new THREE.MeshStandardMaterial({ color: "#475569", metalness: 0.6, roughness: 0.4 });
  const bulbMat = new THREE.MeshStandardMaterial({
    color: "#fef08a",
    emissive: "#fde047",
    emissiveIntensity: 0.7,
  });

  for (let z = 6; z <= 52; z += 11) {
    // Tree
    const tree = new THREE.Group();
    const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.2, 2.8, 10), trunkMat);
    trunk.position.y = 1.4;
    trunk.castShadow = true;
    tree.add(trunk);

    const crown1 = new THREE.Mesh(new THREE.DodecahedronGeometry(1.35, 1), leafMat1);
    crown1.position.set(0, 3.3, 0);
    crown1.castShadow = true;
    tree.add(crown1);

    const crown2 = new THREE.Mesh(new THREE.DodecahedronGeometry(1.0, 1), leafMat2);
    crown2.position.set(0.45, 3.85, -0.3);
    crown2.castShadow = true;
    tree.add(crown2);

    tree.position.set(-1.35, 0.14, z);
    scene.add(tree);

    // Streetlight every other interval
    if (z % 22 === 6) {
      const pole = new THREE.Group();
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 4.6, 8), poleMat);
      shaft.position.y = 2.3;
      shaft.castShadow = true;
      pole.add(shaft);
      const arm = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.06, 0.06), poleMat);
      arm.position.set(-0.4, 4.5, 0);
      pole.add(arm);
      const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.14, 10, 10), bulbMat);
      lamp.position.set(-0.82, 4.42, 0);
      pole.add(lamp);
      pole.position.set(-1.45, 0.14, z + 5.2);
      scene.add(pole);
    }
  }
}

export function buildClinicEntrance(scene) {
  const clinicGroup = new THREE.Group();
  const doorOffsetX = -0.18; // slightly left of footpath center initially

  // Clinic main facade at z = -2.2 .. 0
  const facadeMat = new THREE.MeshStandardMaterial({ color: "#f3eee3", roughness: 0.85 });
  const accentMat = new THREE.MeshStandardMaterial({ color: "#0e5a3a", roughness: 0.65 });
  const frameMat = new THREE.MeshStandardMaterial({ color: "#3b2416", roughness: 0.7 });

  // Left & Right wall pillars flanking recessed entrance alcove
  const leftWall = new THREE.Mesh(new THREE.BoxGeometry(2.6, 4.2, 3.0), facadeMat);
  leftWall.position.set(doorOffsetX - 1.9, 2.1, -1.5);
  leftWall.castShadow = true;
  leftWall.receiveShadow = true;
  clinicGroup.add(leftWall);

  const rightWall = new THREE.Mesh(new THREE.BoxGeometry(2.6, 4.2, 3.0), facadeMat);
  rightWall.position.set(doorOffsetX + 1.9, 2.1, -1.5);
  rightWall.castShadow = true;
  rightWall.receiveShadow = true;
  clinicGroup.add(rightWall);

  // Header lintel wall above doorway (y = 2.25 .. 4.2)
  const lintel = new THREE.Mesh(new THREE.BoxGeometry(1.3, 1.95, 3.0), facadeMat);
  lintel.position.set(doorOffsetX, 3.225, -1.5);
  lintel.castShadow = true;
  clinicGroup.add(lintel);

  // Warm illuminated clinic interior vestibule behind door
  const interiorBack = new THREE.Mesh(
    new THREE.PlaneGeometry(3.4, 3.2),
    new THREE.MeshStandardMaterial({
      color: "#fef3c7",
      emissive: "#fde68a",
      emissiveIntensity: 0.32,
    })
  );
  interiorBack.position.set(doorOffsetX, 1.55, -2.5);
  clinicGroup.add(interiorBack);

  const interiorFloor = new THREE.Mesh(
    new THREE.PlaneGeometry(3.2, 2.7),
    new THREE.MeshStandardMaterial({ color: "#e2e8f0", roughness: 0.45 })
  );
  interiorFloor.rotation.x = -Math.PI / 2;
  interiorFloor.position.set(doorOffsetX, 0.225, -1.3);
  interiorFloor.receiveShadow = true;
  clinicGroup.add(interiorFloor);

  // Clinic medical cross emblem & welcome reception desk visible when door swings open
  const crossMat = new THREE.MeshStandardMaterial({
    color: "#16a34a",
    emissive: "#15803d",
    emissiveIntensity: 0.35,
  });
  const crossV = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.48, 0.04), crossMat);
  crossV.position.set(doorOffsetX + 0.06, 1.65, -2.44);
  clinicGroup.add(crossV);
  const crossH = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.14, 0.04), crossMat);
  crossH.position.set(doorOffsetX + 0.06, 1.65, -2.44);
  clinicGroup.add(crossH);

  const receptionDesk = new THREE.Mesh(
    new THREE.BoxGeometry(1.5, 0.92, 0.52),
    new THREE.MeshStandardMaterial({ color: "#0f766e", roughness: 0.6 })
  );
  receptionDesk.position.set(doorOffsetX + 0.15, 0.68, -1.85);
  clinicGroup.add(receptionDesk);

  const deskTop = new THREE.Mesh(
    new THREE.BoxGeometry(1.58, 0.06, 0.58),
    new THREE.MeshStandardMaterial({ color: "#f8fafc", roughness: 0.35 })
  );
  deskTop.position.set(doorOffsetX + 0.15, 1.16, -1.85);
  clinicGroup.add(deskTop);

  const interiorLight = new THREE.PointLight("#fef08a", 1.8, 9);
  interiorLight.position.set(doorOffsetX, 2.25, -1.25);
  clinicGroup.add(interiorLight);

  // Warm porch light under canopy so wooden door & brass handle stay well-lit at 1m
  const porchLight = new THREE.PointLight("#fff7ed", 2.2, 6);
  porchLight.position.set(doorOffsetX, 2.38, 0.52);
  clinicGroup.add(porchLight);

  // Clinic windows on left and right piers
  const glassMat = new THREE.MeshStandardMaterial({
    color: "#38bdf8",
    roughness: 0.15,
    metalness: 0.4,
    emissive: "#0c4a6e",
    emissiveIntensity: 0.35,
  });
  for (const wx of [doorOffsetX - 1.65, doorOffsetX + 1.65]) {
    const winFrame = new THREE.Mesh(new THREE.BoxGeometry(1.15, 1.25, 0.1), frameMat);
    winFrame.position.set(wx, 1.65, 0.02);
    clinicGroup.add(winFrame);
    const glass = new THREE.Mesh(new THREE.PlaneGeometry(1.0, 1.1), glassMat);
    glass.position.set(wx, 1.65, 0.08);
    clinicGroup.add(glass);
  }

  // Porch & accessibility ramp (z = 0 to z = 1.9, height 0.14 -> 0.22)
  const porch = new THREE.Mesh(
    new THREE.BoxGeometry(4.8, 0.22, 1.4),
    new THREE.MeshStandardMaterial({ color: "#cbd5e1", roughness: 0.85 })
  );
  porch.position.set(doorOffsetX, 0.11, 0.65);
  porch.receiveShadow = true;
  clinicGroup.add(porch);

  const ramp = new THREE.Mesh(
    new THREE.BoxGeometry(1.6, 0.12, 1.5),
    new THREE.MeshStandardMaterial({ color: "#94a3b8", roughness: 0.8 })
  );
  ramp.position.set(doorOffsetX, 0.14, 1.9);
  ramp.rotation.x = 0.055;
  ramp.receiveShadow = true;
  clinicGroup.add(ramp);

  // Stainless steel entrance handrail
  const railMat = new THREE.MeshStandardMaterial({ color: "#e2e8f0", metalness: 0.85, roughness: 0.25 });
  const railBar = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.028, 1.7, 10), railMat);
  railBar.rotation.x = Math.PI / 2 - 0.05;
  railBar.position.set(doorOffsetX + 0.82, 0.92, 1.25);
  clinicGroup.add(railBar);
  for (const pz of [0.48, 1.95]) {
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.028, 0.82, 10), railMat);
    post.position.set(doorOffsetX + 0.82, 0.52, pz);
    clinicGroup.add(post);
  }

  // Canopy overhang & Bilingual Asha Clinic Signboard
  const canopy = new THREE.Mesh(new THREE.BoxGeometry(5.2, 0.14, 1.35), accentMat);
  canopy.position.set(doorOffsetX, 2.52, 0.58);
  canopy.castShadow = true;
  clinicGroup.add(canopy);

  const signboard = new THREE.Mesh(
    new THREE.BoxGeometry(3.2, 0.78, 0.12),
    new THREE.MeshStandardMaterial({ map: makeSignboardTexture(), roughness: 0.4 })
  );
  signboard.position.set(doorOffsetX, 3.05, 0.08);
  signboard.castShadow = true;
  clinicGroup.add(signboard);

  // Potted terracotta plants flanking doorway
  const potMat = new THREE.MeshStandardMaterial({ color: "#b45309", roughness: 0.8 });
  const plantMat = new THREE.MeshStandardMaterial({ color: "#15803d", roughness: 0.8 });
  for (const px of [doorOffsetX - 1.05, doorOffsetX + 1.05]) {
    const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.15, 0.36, 12), potMat);
    pot.position.set(px, 0.4, 0.42);
    pot.castShadow = true;
    clinicGroup.add(pot);
    const bush = new THREE.Mesh(new THREE.DodecahedronGeometry(0.28, 0), plantMat);
    bush.position.set(px, 0.72, 0.42);
    bush.castShadow = true;
    clinicGroup.add(bush);
  }

  // Door Frame (width 1.12m, height 2.15m)
  const doorW = 1.08;
  const doorH = 2.08;
  const jambL = new THREE.Mesh(new THREE.BoxGeometry(0.08, doorH + 0.1, 0.18), frameMat);
  jambL.position.set(doorOffsetX - doorW / 2 - 0.04, 0.22 + doorH / 2, 0.0);
  clinicGroup.add(jambL);

  const jambR = new THREE.Mesh(new THREE.BoxGeometry(0.08, doorH + 0.1, 0.18), frameMat);
  jambR.position.set(doorOffsetX + doorW / 2 + 0.04, 0.22 + doorH / 2, 0.0);
  clinicGroup.add(jambR);

  const jambTop = new THREE.Mesh(new THREE.BoxGeometry(doorW + 0.16, 0.1, 0.18), frameMat);
  jambTop.position.set(doorOffsetX, 0.22 + doorH + 0.05, 0.0);
  clinicGroup.add(jambTop);

  // Hinged Wooden Door + Brass Lever Handle
  const doorPivot = new THREE.Group();
  doorPivot.position.set(doorOffsetX - doorW / 2, 0.22, 0.0);

  const doorPanel = new THREE.Mesh(
    new THREE.BoxGeometry(doorW, doorH, 0.07),
    new THREE.MeshStandardMaterial({ map: makeWoodDoorTexture(), roughness: 0.65 })
  );
  doorPanel.position.set(doorW / 2, doorH / 2, 0);
  doorPanel.castShadow = true;
  doorPanel.receiveShadow = true;
  doorPivot.add(doorPanel);

  // Brass Handle Assembly
  const brassMat = new THREE.MeshStandardMaterial({
    color: "#fbbf24",
    metalness: 0.88,
    roughness: 0.22,
  });
  const handleGroup = new THREE.Group();
  const plate = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.22, 0.02), brassMat);
  handleGroup.add(plate);
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.016, 0.016, 0.07, 10), brassMat);
  stem.rotation.x = Math.PI / 2;
  stem.position.z = 0.04;
  handleGroup.add(stem);
  const lever = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.028, 0.026), brassMat);
  lever.position.set(-0.055, 0, 0.072);
  handleGroup.add(lever);

  // Handle tip anchor for exact 3D->2D projection
  const handleTip = new THREE.Object3D();
  handleTip.position.set(-0.05, 0, 0.08);
  handleGroup.add(handleTip);

  const setHandleSide = (side) => {
    const isRight = side === "right";
    handleGroup.position.set(isRight ? doorW - 0.12 : 0.12, 0.96, 0.045);
    lever.position.x = isRight ? -0.055 : 0.055;
    handleTip.position.x = isRight ? -0.045 : 0.045;
  };
  setHandleSide("right");
  doorPivot.add(handleGroup);
  clinicGroup.add(doorPivot);

  // World-space corners of the doorway for CV bounding box projection
  const doorCorners = [
    new THREE.Object3D(),
    new THREE.Object3D(),
    new THREE.Object3D(),
    new THREE.Object3D(),
  ];
  doorCorners[0].position.set(doorOffsetX - doorW / 2, 0.22, 0.05);
  doorCorners[1].position.set(doorOffsetX + doorW / 2, 0.22, 0.05);
  doorCorners[2].position.set(doorOffsetX - doorW / 2, 0.22 + doorH, 0.05);
  doorCorners[3].position.set(doorOffsetX + doorW / 2, 0.22 + doorH, 0.05);
  doorCorners.forEach((c) => clinicGroup.add(c));

  scene.add(clinicGroup);
  return {
    clinicGroup,
    doorPivot,
    handleTip,
    doorCorners,
    doorOffsetX,
    setHandleSide,
  };
}

export function buildOpenDrain() {
  const group = new THREE.Group();
  const concreteMat = new THREE.MeshStandardMaterial({ color: "#64748b", roughness: 0.92 });
  const voidMat = new THREE.MeshStandardMaterial({ color: "#090b0f", roughness: 0.4 });
  const waterMat = new THREE.MeshStandardMaterial({
    color: "#1e293b",
    roughness: 0.15,
    metalness: 0.4,
  });
  const ironMat = new THREE.MeshStandardMaterial({ color: "#3f3f46", metalness: 0.7, roughness: 0.5 });

  // Sunken dark drain channel
  const trench = new THREE.Mesh(new THREE.BoxGeometry(1.65, 0.18, 0.78), voidMat);
  trench.position.set(0, 0.07, 0);
  group.add(trench);

  const water = new THREE.Mesh(new THREE.PlaneGeometry(1.55, 0.68), waterMat);
  water.rotation.x = -Math.PI / 2;
  water.position.set(0, 0.162, 0);
  group.add(water);

  // Broken concrete curb slabs framing the pit
  for (const dz of [-0.43, 0.43]) {
    const rim = new THREE.Mesh(new THREE.BoxGeometry(1.78, 0.08, 0.1), concreteMat);
    rim.position.set(0, 0.17, dz);
    rim.castShadow = true;
    group.add(rim);
  }
  // Two displaced/bent iron grate bars
  for (const bx of [-0.58, -0.36]) {
    const bar = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.04, 0.76), ironMat);
    bar.position.set(bx, 0.175, 0.03);
    bar.rotation.y = 0.08;
    group.add(bar);
  }

  group.visible = false;
  return group;
}

export function buildParkedScooter() {
  const group = new THREE.Group();
  const bodyMat = new THREE.MeshStandardMaterial({ color: "#b91c1c", metalness: 0.3, roughness: 0.4 });
  const tireMat = new THREE.MeshStandardMaterial({ color: "#18181b", roughness: 0.9 });
  const seatMat = new THREE.MeshStandardMaterial({ color: "#27272a", roughness: 0.85 });
  const chromeMat = new THREE.MeshStandardMaterial({ color: "#e2e8f0", metalness: 0.85, roughness: 0.2 });

  // Front & rear wheels
  for (const wz of [-0.52, 0.52]) {
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.12, 16), tireMat);
    wheel.rotation.z = Math.PI / 2;
    wheel.position.set(0, 0.22, wz);
    wheel.castShadow = true;
    group.add(wheel);
  }

  // Floorboard & rear body cowl
  const deck = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.12, 0.78), seatMat);
  deck.position.set(0, 0.3, 0);
  deck.castShadow = true;
  group.add(deck);

  const rearBody = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.42, 0.72), bodyMat);
  rearBody.position.set(0, 0.52, 0.32);
  rearBody.castShadow = true;
  group.add(rearBody);

  const seat = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.14, 0.64), seatMat);
  seat.position.set(0, 0.78, 0.28);
  seat.castShadow = true;
  group.add(seat);

  // Front shield & steering column
  const shield = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.72, 0.22), bodyMat);
  shield.position.set(0, 0.65, -0.44);
  shield.rotation.x = -0.2;
  shield.castShadow = true;
  group.add(shield);

  const handlebar = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.68, 10), chromeMat);
  handlebar.rotation.z = Math.PI / 2;
  handlebar.position.set(0, 1.06, -0.38);
  group.add(handlebar);

  const headlight = new THREE.Mesh(
    new THREE.SphereGeometry(0.08, 10, 10),
    new THREE.MeshStandardMaterial({ color: "#fef9c3", emissive: "#fef08a", emissiveIntensity: 0.6 })
  );
  headlight.position.set(0, 1.0, -0.48);
  group.add(headlight);

  group.rotation.y = 0.35;
  group.visible = false;
  return group;
}

export function buildWhiteCane() {
  const caneGroup = new THREE.Group();
  const whiteMat = new THREE.MeshStandardMaterial({ color: "#f8fafc", roughness: 0.35 });
  const redMat = new THREE.MeshStandardMaterial({ color: "#ef4444", roughness: 0.4 });
  const gripMat = new THREE.MeshStandardMaterial({ color: "#1e293b", roughness: 0.85 });

  // Shaft extending forward-downward from hand height into camera lower-right view
  const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.01, 1.2, 10), whiteMat);
  shaft.rotation.x = -Math.PI / 2 + 0.42;
  shaft.position.set(0, -0.2, -0.58);
  caneGroup.add(shaft);

  const redTip = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.014, 0.24, 10), redMat);
  redTip.rotation.x = -Math.PI / 2 + 0.42;
  redTip.position.set(0, -0.43, -1.12);
  caneGroup.add(redTip);

  const grip = new THREE.Mesh(new THREE.CylinderGeometry(0.016, 0.014, 0.18, 10), gripMat);
  grip.rotation.x = -Math.PI / 2 + 0.42;
  grip.position.set(0, -0.02, -0.1);
  caneGroup.add(grip);

  return caneGroup;
}

export function buildReachingHand() {
  const handGroup = new THREE.Group();
  const skinMat = new THREE.MeshStandardMaterial({ color: "#b67a54", roughness: 0.7 });
  const cuffMat = new THREE.MeshStandardMaterial({ color: "#334155", roughness: 0.85 });

  const sleeve = new THREE.Mesh(new THREE.CylinderGeometry(0.042, 0.048, 0.24, 12), cuffMat);
  sleeve.rotation.x = Math.PI / 2;
  sleeve.position.z = 0.16;
  handGroup.add(sleeve);

  const palm = new THREE.Mesh(new THREE.BoxGeometry(0.085, 0.032, 0.095), skinMat);
  palm.position.set(0, 0, -0.01);
  palm.castShadow = true;
  handGroup.add(palm);

  // Four fingers reaching slightly forward
  for (let i = 0; i < 4; i++) {
    const f = new THREE.Mesh(new THREE.CapsuleGeometry(0.0085, 0.055, 4, 8), skinMat);
    f.rotation.x = Math.PI / 2 - 0.15;
    f.position.set(-0.03 + i * 0.02, 0.004, -0.082);
    handGroup.add(f);
  }
  // Thumb
  const thumb = new THREE.Mesh(new THREE.CapsuleGeometry(0.009, 0.04, 4, 8), skinMat);
  thumb.rotation.set(Math.PI / 2, 0, -0.45);
  thumb.position.set(-0.05, 0.004, -0.032);
  handGroup.add(thumb);

  const fingertip = new THREE.Object3D();
  fingertip.position.set(0, 0.005, -0.105);
  handGroup.add(fingertip);

  handGroup.visible = false;
  return { handGroup, fingertip };
}
