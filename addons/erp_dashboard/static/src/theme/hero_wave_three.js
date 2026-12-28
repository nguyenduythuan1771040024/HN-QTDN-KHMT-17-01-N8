/** @odoo-module **/

/**
 * DaiNam Tech ERP — Subtle Three.js WebGL Network Wave for Royal Hero banners
 * (.mkt-hero and .erp-hero).
 *   - Uses local bundled /erp_dashboard/static/lib/three/three.min.js (zero CDN)
 *   - Toggleable via `dn_style_c_3d_hero` in localStorage (UX Drawer switch)
 *   - Auto-pauses on hidden tab, off-screen, or prefers-reduced-motion
 */

const KEY_3D = "dn_style_c_3d_hero";

function is3DEnabled() {
    try {
        const v = localStorage.getItem(KEY_3D);
        return v === null ? true : v === "true";
    } catch {
        return true;
    }
}

const activeInstances = new Map();

function destroyInstance(heroEl) {
    const inst = activeInstances.get(heroEl);
    if (!inst) return;
    inst.dispose();
    activeInstances.delete(heroEl);
}

function mountWaveOnHero(heroEl) {
    if (!heroEl || activeInstances.has(heroEl)) return;
    if (!is3DEnabled()) return;
    if (!window.THREE) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const canvas = document.createElement("canvas");
    canvas.className = "dn-odoo-hero-canvas";
    canvas.setAttribute("aria-hidden", "true");
    heroEl.prepend(canvas);

    let renderer;
    try {
        renderer = new window.THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
    } catch {
        canvas.remove();
        return;
    }

    const THREE = window.THREE;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(48, 1, 0.1, 120);
    camera.position.set(0, 3.1, 9.6);
    camera.lookAt(0, 0.25, 0);

    // 1. Sculpted 3D Flowing Silk Ribbon Mesh (1:1 match with Web Portal hero-three.js,
    //    widened so it fills ultra-wide Odoo header banners edge-to-edge)
    const segX = 80;
    const segY = 24;
    const planeW = 48;
    const planeH = 16;
    const ribbonGeo = new THREE.PlaneGeometry(planeW, planeH, segX, segY);
    const rPos = ribbonGeo.attributes.position;
    const rCols = new Float32Array(rPos.count * 3);
    const cIndigo = new THREE.Color(0x1e3a8a);
    const cCobalt = new THREE.Color(0x2563eb);
    const cCyan = new THREE.Color(0x06b6d4);
    const cTeal = new THREE.Color(0x0d9488);
    const cEmerald = new THREE.Color(0x34d399);
    const tmp = new THREE.Color();

    for (let i = 0; i < rPos.count; i++) {
        const x = rPos.getX(i);
        const u = (x + planeW / 2) / planeW;
        if (u < 0.28) tmp.copy(cIndigo).lerp(cCobalt, u / 0.28);
        else if (u < 0.55) tmp.copy(cCobalt).lerp(cCyan, (u - 0.28) / 0.27);
        else if (u < 0.8) tmp.copy(cCyan).lerp(cTeal, (u - 0.55) / 0.25);
        else tmp.copy(cTeal).lerp(cEmerald, (u - 0.8) / 0.2);
        rCols[i * 3] = tmp.r;
        rCols[i * 3 + 1] = tmp.g;
        rCols[i * 3 + 2] = tmp.b;
    }
    ribbonGeo.setAttribute("color", new THREE.BufferAttribute(rCols, 3));

    const ribbonMat = new THREE.MeshBasicMaterial({
        vertexColors: true,
        transparent: true,
        opacity: 0.48,
        side: THREE.DoubleSide,
        depthWrite: false,
    });
    const ribbon = new THREE.Mesh(ribbonGeo, ribbonMat);
    ribbon.rotation.x = -Math.PI * 0.42;
    ribbon.position.set(0, -0.35, -1.0);
    scene.add(ribbon);

    // 2. Crisp Luminous Wireframe Contour Overlay (shares ribbonGeo so lines wave in sync!)
    const wireMat = new THREE.MeshBasicMaterial({
        color: 0x7dd3fc,
        wireframe: true,
        transparent: true,
        opacity: 0.24,
        depthWrite: false,
    });
    const wireMesh = new THREE.Mesh(ribbonGeo, wireMat);
    wireMesh.rotation.copy(ribbon.rotation);
    wireMesh.position.set(0, -0.28, -1.0);
    scene.add(wireMesh);

    // 3. Glowing Particle Crests hovering across the full ribbon width
    const pCount = 260;
    const pPos = new Float32Array(pCount * 3);
    const pCol = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount; i++) {
        const u = Math.random();
        pPos[i * 3] = (u - 0.5) * 44;
        pPos[i * 3 + 1] = (Math.random() - 0.25) * 3.6;
        pPos[i * 3 + 2] = (Math.random() - 0.5) * 8;
        tmp.copy(u < 0.5 ? cCyan : cEmerald);
        pCol[i * 3] = tmp.r;
        pCol[i * 3 + 1] = tmp.g;
        pCol[i * 3 + 2] = tmp.b;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
    pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
    const pMat = new THREE.PointsMaterial({ size: 0.16, vertexColors: true, transparent: true, opacity: 0.9, depthWrite: false });
    const particles = new THREE.Points(pGeo, pMat);
    scene.add(particles);

    // 4. Symmetrical Glowing Network Arcs soaring across BOTH sides of the banner
    const arcsData = [
        [[-18.0, 1.4, -1.8], [-13.5, 4.1, -2.5], [-8.8, 2.0, -1.6]],
        [[-14.5, 0.4, -1.2], [-10.0, 3.3, -2.2], [-5.2, 1.6, -1.4]],
        [[5.2, 1.6, -1.4], [10.0, 3.5, -2.2], [14.5, 0.5, -1.2]],
        [[8.8, 2.0, -1.6], [13.5, 4.2, -2.5], [18.0, 1.5, -1.8]],
    ];
    const lineMat = new THREE.LineBasicMaterial({ color: 0x2dd4bf, transparent: true, opacity: 0.72 });
    const dotGeo = new THREE.SphereGeometry(0.22, 12, 12);
    const dotMat = new THREE.MeshBasicMaterial({ color: 0x67e8f9 });
    const pulseMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
    const pulses = [];

    arcsData.forEach((pts, idx) => {
        const curve = new THREE.QuadraticBezierCurve3(
            new THREE.Vector3(...pts[0]),
            new THREE.Vector3(...pts[1]),
            new THREE.Vector3(...pts[2])
        );
        const lg = new THREE.BufferGeometry().setFromPoints(curve.getPoints(32));
        scene.add(new THREE.Line(lg, lineMat));
        const n1 = new THREE.Mesh(dotGeo, dotMat);
        n1.position.set(...pts[0]);
        scene.add(n1);
        const n2 = new THREE.Mesh(dotGeo, dotMat);
        n2.position.set(...pts[2]);
        scene.add(n2);
        const pulse = new THREE.Mesh(new THREE.SphereGeometry(0.11, 8, 8), pulseMat);
        scene.add(pulse);
        pulses.push({ mesh: pulse, curve, offset: idx * 0.25 });
    });

    let alive = true;
    let px = 0;
    let py = 0;
    const onMove = (e) => {
        px = (e.clientX / Math.max(1, window.innerWidth) - 0.5) * 2;
        py = (e.clientY / Math.max(1, window.innerHeight) - 0.5) * 2;
    };
    document.addEventListener("pointermove", onMove, { passive: true });

    const resize = () => {
        const w = heroEl.clientWidth || 1280;
        const h = heroEl.clientHeight || 220;
        renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
        renderer.setSize(w, h, false);
        camera.aspect = w / Math.max(1, h);
        camera.updateProjectionMatrix();
    };
    resize();
    window.addEventListener("resize", resize);

    const baseX = new Float32Array(rPos.count);
    const baseY = new Float32Array(rPos.count);
    for (let i = 0; i < rPos.count; i++) {
        baseX[i] = rPos.getX(i);
        baseY[i] = rPos.getY(i);
    }
    const clock = new THREE.Clock();
    let rafId = 0;

    function tick() {
        if (!alive) return;
        rafId = requestAnimationFrame(tick);
        if (!heroEl.isConnected) {
            destroyInstance(heroEl);
            return;
        }
        if (document.visibilityState !== "visible") return;
        const t = clock.getElapsedTime();
        for (let i = 0; i < rPos.count; i++) {
            const x = baseX[i];
            const y = baseY[i];
            const z = Math.sin(x * 0.22 + t * 0.85) * 1.65
                + Math.cos(y * 0.34 + t * 0.65) * 1.15
                + Math.sin((x - y) * 0.16 - t * 0.48) * 0.9;
            rPos.setZ(i, z);
        }
        rPos.needsUpdate = true;
        particles.position.y = Math.sin(t * 0.4) * 0.22;
        pulses.forEach((pl) => pl.mesh.position.copy(pl.curve.getPointAt((t * 0.25 + pl.offset) % 1)));
        camera.position.x += (px * 1.4 - camera.position.x) * 0.035;
        camera.position.y += (3.1 - py * 0.4 - camera.position.y) * 0.04;
        camera.lookAt(0, 0.25, 0);
        renderer.render(scene, camera);
    }
    tick();

    activeInstances.set(heroEl, {
        dispose() {
            alive = false;
            cancelAnimationFrame(rafId);
            window.removeEventListener("resize", resize);
            document.removeEventListener("pointermove", onMove);
            try { renderer.dispose(); } catch { /* ignore */ }
            canvas.remove();
        },
    });
}

function scanHeroes() {
    if (!is3DEnabled()) {
        for (const el of [...activeInstances.keys()]) destroyInstance(el);
        return;
    }
    document.querySelectorAll(".mkt-hero, .erp-hero").forEach((el) => {
        if (!activeInstances.has(el)) mountWaveOnHero(el);
    });
    for (const el of [...activeInstances.keys()]) {
        if (!el.isConnected) destroyInstance(el);
    }
}

window.dnSetHero3D = function (enabled) {
    try { localStorage.setItem(KEY_3D, String(!!enabled)); } catch { /* ignore */ }
    scanHeroes();
};
window.dnGetHero3D = is3DEnabled;

function boot() {
    scanHeroes();
    let queued = false;
    const obs = new MutationObserver(() => {
        if (queued) return;
        queued = true;
        requestAnimationFrame(() => { queued = false; scanHeroes(); });
    });
    obs.observe(document.body, { childList: true, subtree: true });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
} else {
    boot();
}
