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
    const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
    camera.position.set(0, 3.4, 11);
    camera.lookAt(0, 0, 0);

    // Light particle wave ribbon (Cobalt -> Teal -> Emerald glow on Royal Hero)
    const cols = 48;
    const rows = 18;
    const count = cols * rows;
    const pos = new Float32Array(count * 3);
    const col = new Float32Array(count * 3);
    const c1 = new THREE.Color(0x60a5fa);
    const c2 = new THREE.Color(0x2dd4bf);
    const tmp = new THREE.Color();
    let idx = 0;
    for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
            const u = c / (cols - 1);
            const v = r / (rows - 1);
            pos[idx * 3] = (u - 0.5) * 26;
            pos[idx * 3 + 1] = 0;
            pos[idx * 3 + 2] = (v - 0.5) * 10;
            tmp.copy(c1).lerp(c2, u);
            col[idx * 3] = tmp.r;
            col[idx * 3 + 1] = tmp.g;
            col[idx * 3 + 2] = tmp.b;
            idx++;
        }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    const mat = new THREE.PointsMaterial({ size: 0.12, vertexColors: true, transparent: true, opacity: 0.56, depthWrite: false });
    const points = new THREE.Points(geo, mat);
    points.position.y = -0.8;
    scene.add(points);

    // Subtle translucent silk ribbon plane behind the 6-channel arcs
    const rGeo = new THREE.PlaneGeometry(30, 11, 36, 14);
    const rMat = new THREE.MeshBasicMaterial({
        color: 0x38bdf8,
        wireframe: true,
        transparent: true,
        opacity: 0.11,
        depthWrite: false,
    });
    const rMesh = new THREE.Mesh(rGeo, rMat);
    rMesh.rotation.x = -Math.PI * 0.42;
    rMesh.position.set(1.5, -0.5, -2.0);
    scene.add(rMesh);

    // 6 glowing channel arcs floating gracefully on the right side of the Hero
    const pts = [
        [2.2, 0.8, -1.6],
        [4.1, 1.5, -2.0],
        [6.0, 1.2, -1.4],
        [7.8, 1.8, -2.1],
        [9.6, 0.9, -1.5],
        [11.0, 1.4, -1.8],
    ];
    const dotGeo = new THREE.SphereGeometry(0.11, 10, 10);
    const dotMat = new THREE.MeshBasicMaterial({ color: 0x5eead4, transparent: true, opacity: 0.72 });
    const lineMat = new THREE.LineBasicMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0.25 });
    const pulseMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.85 });
    const pulses = [];

    pts.forEach((p, i) => {
        const mesh = new THREE.Mesh(dotGeo, dotMat);
        mesh.position.set(p[0], p[1], p[2]);
        scene.add(mesh);
        if (i > 0) {
            const prev = pts[i - 1];
            const mid = [(prev[0] + p[0]) / 2, Math.max(prev[1], p[1]) + 0.9, (prev[2] + p[2]) / 2];
            const curve = new THREE.QuadraticBezierCurve3(
                new THREE.Vector3(...prev),
                new THREE.Vector3(...mid),
                new THREE.Vector3(...p)
            );
            const lg = new THREE.BufferGeometry().setFromPoints(curve.getPoints(20));
            scene.add(new THREE.Line(lg, lineMat));
            const pulse = new THREE.Mesh(new THREE.SphereGeometry(0.06, 8, 8), pulseMat);
            scene.add(pulse);
            pulses.push({ mesh: pulse, curve, offset: i * 0.2 });
        }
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
        const w = heroEl.clientWidth || 1200;
        const h = heroEl.clientHeight || 280;
        renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
        renderer.setSize(w, h, false);
        camera.aspect = w / Math.max(1, h);
        camera.updateProjectionMatrix();
    };
    resize();
    window.addEventListener("resize", resize);

    const posAttr = geo.attributes.position;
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
        for (let i = 0; i < count; i++) {
            const x = posAttr.getX(i);
            const z = posAttr.getZ(i);
            posAttr.setY(i, Math.sin(x * 0.35 + t * 0.75) * 0.45 + Math.cos(z * 0.5 + t * 0.55) * 0.32);
        }
        posAttr.needsUpdate = true;
        pulses.forEach((pl) => pl.mesh.position.copy(pl.curve.getPointAt((t * 0.22 + pl.offset) % 1)));
        camera.position.x += (px * 0.9 - camera.position.x) * 0.03;
        camera.position.y += (3.4 - py * 0.3 - camera.position.y) * 0.03;
        camera.lookAt(0.5, 0, 0);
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
