/**
 * DaiNam Tech — Hero Interactive Stage Round 2:
 *   1. Sculpted Three.js WebGL Silk Ribbon Wave (Royal Indigo -> Cobalt -> Teal -> Emerald)
 *      + luminous ridge wireframe + glowing 6-channel network arcs visibly framing BOTH sides
 *      and rising smoothly behind the tab strip (Runey signature feel!)
 *   2. Interactive 7-Tab App Preview switcher (420ms spring cross-fade, Light/Dark modes)
 *   3. Scroll Storytelling (0 -> 580px) driving camera glide + preview lift
 *   4. Zero external CDN, auto-pause on hidden tab / off-screen / prefers-reduced-motion
 */
(function () {
    "use strict";

    const MODULES = [
        {
            key: "marketing",
            label: "Marketing Hub",
            dark: true,
            url: "erp.dainam.vn/marketing-hub",
            pill: "Live • 6+2 Kênh",
            title: "Command Center & Vòng lặp Tối ưu Khép kín",
            sub: "Đồng bộ 1st-party Web Traffic, Meta CAPI hai chiều, A/B Z-Test và duyệt đề xuất Human-in-the-Loop.",
            kpis: [
                { lbl: "Blended MER", val: "7.43x", note: "Doanh thu thực ERP / Chi Ads" },
                { lbl: "Meta ROAS", val: "4.47x", note: "EMQ 8.5 / 10 khớp server-side" },
                { lbl: "Bảo vệ Kill Switch", val: "SẴN SÀNG", note: "Tuân thủ Luật 91/2025 & NĐ 91" },
            ],
            rows: [
                { txt: "SMTP → Telegram Fallback", tag: "Zero Dup" },
                { txt: "Audience SHA-256 Sync", tag: "CAPI v2" },
                { txt: "AI Copilot lập chiến dịch Draft", tag: "HITL" },
            ],
        },
        {
            key: "crm",
            label: "CRM & Leads",
            dark: false,
            url: "erp.dainam.vn/crm/customer-360",
            pill: "RFM Real-time",
            title: "Hồ sơ Khách hàng 360° & Cảnh báo Rời bỏ",
            sub: "Hợp nhất Lead từ Web Portal, Chatbot CSKH và Facebook Ads với điểm chất lượng RFM.",
            kpis: [
                { lbl: "Hồ sơ đồng bộ", val: "100%", note: "Backfill fbclid / fbc / fbp" },
                { lbl: "Lead nóng AI", val: "Ưu tiên", note: "Gắn thẻ phân khúc tự động" },
                { lbl: "Nguy cơ rời bỏ", val: "Cảnh báo sớm", note: "Tự kích hoạt Win-back 1-1" },
            ],
            rows: [
                { txt: "Chấm điểm RFM & Hành vi Web", tag: "Tự động" },
                { txt: "Khử trùng SĐT / Email", tag: "Single Source" },
                { txt: "Emergency Exit khi khiếu nại", tag: "Luật 91" },
            ],
        },
        {
            key: "orders",
            label: "Đơn hàng & Kho",
            dark: false,
            url: "erp.dainam.vn/orders/attribution",
            pill: "Server-side CAPI",
            title: "Đơn hàng, Công nợ & Quy kết Doanh thu",
            sub: "Trừ tồn kho tức thì, đối soát Last-Touch / First-Touch / Linear và bắn ngược Purchase lên Meta.",
            kpis: [
                { lbl: "Quy kết đa chạm", val: "3 mô hình", note: "Last · First · Linear" },
                { lbl: "Phát hành hóa đơn", val: "1 chạm", note: "Theo dõi thu hồi công nợ" },
                { lbl: "Cảnh báo tồn thấp", val: "Tự động", note: "Nhắc AI dừng chạy mã hết hàng" },
            ],
            rows: [
                { txt: "Đơn xác nhận → Trừ tồn kho", tag: "Đồng bộ" },
                { txt: "Hóa đơn → Nhắc hạn thanh toán", tag: "ZNS/Email" },
                { txt: "Purchase Event → Meta CAPI", tag: "Deduplicated" },
            ],
        },
        {
            key: "tasks",
            label: "Công việc KPI",
            dark: true,
            url: "erp.dainam.vn/tasks/kanban",
            pill: "Tự sinh đầu việc",
            title: "Điều phối Công việc & Bám sát Hạn chót KPI",
            sub: "Tự tạo đầu việc triển khai ngay khi có đơn hàng xác nhận hoặc chiến dịch Marketing mới.",
            kpis: [
                { lbl: "Kanban & Lịch", val: "4 trạng thái", note: "Kéo thả mượt thời gian thực" },
                { lbl: "Cảnh báo quá hạn", val: "Tức thì", note: "Đẩy thông báo lên Dashboard" },
                { lbl: "Liên thông đơn hàng", val: "100%", note: "Truy ngược nguồn chiến dịch" },
            ],
            rows: [
                { txt: "Chiến dịch mới → Giao việc nội dung", tag: "Auto" },
                { txt: "Đơn hàng chốt → Giao việc triển khai", tag: "Auto" },
                { txt: "Thống kê tiến độ theo phòng ban", tag: "KPI" },
            ],
        },
        {
            key: "hr",
            label: "Nhân sự",
            dark: false,
            url: "erp.dainam.vn/hr/employees",
            pill: "1.000+ Hồ sơ",
            title: "Quản trị Nhân sự & Hồ sơ Tập trung",
            sub: "Chuẩn hóa dữ liệu 1.000 nhân viên Việt Nam, định dạng ngày dd/MM/yyyy và mã CCCD 12 số.",
            kpis: [
                { lbl: "Quy mô mẫu", val: "1.000 NV", note: "Phân quyền RBAC chặt chẽ" },
                { lbl: "Định dạng chuẩn", val: "dd/MM/yyyy", note: "Đồng nhất List/Form/Kanban" },
                { lbl: "Quét giấy tờ", val: "Vision OCR", note: "Che PII qua lớp DLP trước lưu" },
            ],
            rows: [
                { txt: "Hồ sơ & Hợp đồng lao động", tag: "Bảo mật" },
                { txt: "Cấp tài khoản tự động theo vai trò", tag: "RBAC" },
                { txt: "Liên kết giao việc & đánh giá KPI", tag: "Liên thông" },
            ],
        },
        {
            key: "qlvb",
            label: "Văn bản QLVB",
            dark: false,
            url: "erp.dainam.vn/documents/qlvb",
            pill: "Audit Trail",
            title: "Quản lý Văn bản Đến / Đi & Phê duyệt Ngân sách",
            sub: "Mọi đề xuất mở rộng ngân sách quảng cáo và chiến dịch lớn đều tự động lưu vết thành văn bản đi.",
            kpis: [
                { lbl: "Văn bản đi / đến", val: "Số hóa 100%", note: "Phân loại & tìm kiếm tức thì" },
                { lbl: "Phê duyệt phụ lục", val: "RBAC Lock", note: "Chặn sửa sai thẩm quyền" },
                { lbl: "Lưu vết tự động", val: "Marketing", note: "Nối thẳng từ AI Optimizer" },
            ],
            rows: [
                { txt: "Tăng ngân sách >15% → Lập hồ sơ", tag: "Approval" },
                { txt: "Gắn thẻ hạn xử lý công văn", tag: "SLA" },
                { txt: "Tra cứu lịch sử phát hành", tag: "Immutable" },
            ],
        },
        {
            key: "ai",
            label: "AI & DLP",
            dark: true,
            url: "erp.dainam.vn/ai-governance",
            pill: "Zero-Trust DLP",
            title: "Trợ lý AI, Vision OCR & Kiểm soát An toàn DLP",
            sub: "Tự động che CCCD/SĐT, chặn 100% Prompt Injection và chụp bản sao lưu Snapshot trước mọi lệnh ghi.",
            kpis: [
                { lbl: "Chặn Prompt Injection", val: "100%", note: "Kiểm duyệt thời gian thực" },
                { lbl: "Bản sao lưu gốc", val: "ai.audit.backup", note: "Khôi phục 1 chạm (Admin)" },
                { lbl: "AI Cache tiết kiệm", val: "Tối ưu", note: "Quản lý hạn mức Token tháng" },
            ],
            rows: [
                { txt: "Masking CCCD, SĐT, API Token", tag: "DLP" },
                { txt: "Nhật ký kiểm toán bất biến", tag: "Audit Log" },
                { txt: "Công tắc Ngắt khẩn cấp AI", tag: "Kill Switch" },
            ],
        },
    ];

    function renderModule(mod, shell, panel) {
        panel.classList.add("is-swapping");
        setTimeout(() => {
            shell.classList.toggle("is-dark", !!mod.dark);
            const urlEl = shell.querySelector("[data-pv-url]");
            const pillEl = shell.querySelector("[data-pv-pill]");
            if (urlEl) urlEl.textContent = mod.url;
            if (pillEl) pillEl.textContent = mod.pill;

            panel.innerHTML = `
                <div class="dn-pv-head">
                    <div>
                        <h3 class="dn-pv-title">${mod.title}</h3>
                        <p class="dn-pv-sub">${mod.sub}</p>
                    </div>
                </div>
                <div class="dn-pv-kpis">
                    ${mod.kpis.map((k) => `
                        <div class="dn-pv-kpi">
                            <div class="dn-pv-kpi-lbl">${k.lbl}</div>
                            <div class="dn-pv-kpi-val">${k.val}</div>
                            <div class="dn-pv-kpi-note">${k.note}</div>
                        </div>
                    `).join("")}
                </div>
                <div class="dn-pv-rows">
                    ${mod.rows.map((r) => `
                        <div class="dn-pv-row">
                            <span>${r.txt}</span>
                            <span class="dn-pv-tag">${r.tag}</span>
                        </div>
                    `).join("")}
                </div>
            `;
            requestAnimationFrame(() => panel.classList.remove("is-swapping"));
        }, 180);
    }

    function initTabsAndScroll() {
        const tabs = [...document.querySelectorAll(".dn-hero-tab")];
        const shell = document.getElementById("dnPreviewShell");
        const panel = document.getElementById("dnPreviewPanel");
        if (!shell || !panel || !tabs.length) return;

        let activeIdx = 0;
        let userClicked = false;

        function setTab(idx, fromUser = false) {
            if (idx === activeIdx && !fromUser) return;
            activeIdx = idx;
            if (fromUser) userClicked = true;
            tabs.forEach((t, i) => {
                t.classList.toggle("is-active", i === idx);
                t.setAttribute("aria-selected", String(i === idx));
            });
            renderModule(MODULES[idx], shell, panel);
        }

        tabs.forEach((tab, idx) => {
            tab.addEventListener("click", () => setTab(idx, true));
        });

        shell.classList.toggle("is-dark", !!MODULES[0].dark);

        const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        let scrollProgress = 0;
        function onScroll() {
            const p = Math.min(1, Math.max(0, window.scrollY / 560));
            scrollProgress = p;
            if (!reduceMotion) {
                const lift = (22 * (1 - p)).toFixed(2);
                const scale = (0.97 + 0.03 * p).toFixed(4);
                shell.style.setProperty("--scroll-lift", `${lift}px`);
                shell.style.setProperty("--scroll-scale", scale);
            }
            if (!userClicked && p > 0.38 && p < 0.75 && activeIdx === 0) {
                setTab(1, false);
            }
        }
        window.addEventListener("scroll", onScroll, { passive: true });
        onScroll();

        window.__dnHeroScroll = () => scrollProgress;
    }

    function initThreeWave() {
        const canvas = document.getElementById("dnHeroWaveCanvas");
        const stage = document.getElementById("dnHeroStage");
        if (!canvas || !stage || !window.THREE) return;
        if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

        let renderer;
        try {
            renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
        } catch {
            return;
        }

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(46, 1, 0.1, 100);
        camera.position.set(0, 3.8, 13.5);
        camera.lookAt(0, 0.4, 0);

        // 1. Sculpted 3D Flowing Silk Ribbon Mesh (unmistakable dramatic wave!)
        const segX = 72;
        const segY = 26;
        const ribbonGeo = new THREE.PlaneGeometry(34, 15, segX, segY);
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
            const u = (x + 17) / 34;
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
            opacity: 0.42,
            side: THREE.DoubleSide,
            depthWrite: false,
        });
        const ribbon = new THREE.Mesh(ribbonGeo, ribbonMat);
        ribbon.rotation.x = -Math.PI * 0.42;
        ribbon.position.set(0, 0.3, -1.2);
        scene.add(ribbon);

        // 2. Crisp Luminous Wireframe Contour Overlay (gives futuristic fintech silk lines!)
        const wireMat = new THREE.MeshBasicMaterial({
            color: 0x7dd3fc,
            wireframe: true,
            transparent: true,
            opacity: 0.22,
            depthWrite: false,
        });
        const wireMesh = new THREE.Mesh(ribbonGeo, wireMat);
        wireMesh.rotation.copy(ribbon.rotation);
        wireMesh.position.set(0, 0.36, -1.2);
        scene.add(wireMesh);

        // 3. Glowing Particle Crests hovering right along the ribbon edges
        const pCount = 260;
        const pPos = new Float32Array(pCount * 3);
        const pCol = new Float32Array(pCount * 3);
        for (let i = 0; i < pCount; i++) {
            const u = Math.random();
            pPos[i * 3] = (u - 0.5) * 30;
            pPos[i * 3 + 1] = (Math.random() - 0.2) * 3.8;
            pPos[i * 3 + 2] = (Math.random() - 0.5) * 8;
            tmp.copy(u < 0.5 ? cCyan : cEmerald);
            pCol[i * 3] = tmp.r;
            pCol[i * 3 + 1] = tmp.g;
            pCol[i * 3 + 2] = tmp.b;
        }
        const pGeo = new THREE.BufferGeometry();
        pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
        pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
        const pMat = new THREE.PointsMaterial({ size: 0.14, vertexColors: true, transparent: true, opacity: 0.9, depthWrite: false });
        scene.add(new THREE.Points(pGeo, pMat));

        // 4. Visible 6-Channel Glowing Arcs soaring prominently across BOTH open skies beside the mockup
        const arcsData = [
            [[-13.5, 2.2, -1.6], [-11.0, 4.9, -2.5], [-8.0, 3.0, -1.6]],
            [[-11.8, 1.0, -1.2], [-9.2, 3.9, -2.2], [-6.6, 2.4, -1.5]],
            [[6.6, 2.4, -1.5], [9.2, 4.2, -2.4], [12.0, 1.2, -1.2]],
            [[8.0, 3.0, -1.6], [11.2, 5.1, -2.6], [13.8, 2.3, -1.6]],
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
            const g = new THREE.BufferGeometry().setFromPoints(curve.getPoints(32));
            scene.add(new THREE.Line(g, lineMat));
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

        let pointerX = 0;
        let pointerY = 0;
        document.addEventListener("pointermove", (ev) => {
            pointerX = (ev.clientX / Math.max(1, window.innerWidth) - 0.5) * 2;
            pointerY = (ev.clientY / Math.max(1, window.innerHeight) - 0.5) * 2;
        }, { passive: true });

        function resize() {
            const w = stage.clientWidth || 1280;
            const h = stage.clientHeight || 440;
            renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
            renderer.setSize(w, h, false);
            camera.aspect = w / Math.max(1, h);
            camera.updateProjectionMatrix();
        }
        resize();
        window.addEventListener("resize", resize);

        let running = true;
        let inView = true;
        const io = new IntersectionObserver((entries) => {
            inView = entries[0]?.isIntersecting ?? true;
        }, { threshold: 0.04 });
        io.observe(stage);
        document.addEventListener("visibilitychange", () => {
            running = document.visibilityState === "visible";
        });

        const clock = new THREE.Clock();
        const baseX = new Float32Array(rPos.count);
        const baseY = new Float32Array(rPos.count);
        for (let i = 0; i < rPos.count; i++) {
            baseX[i] = rPos.getX(i);
            baseY[i] = rPos.getY(i);
        }

        function animate() {
            requestAnimationFrame(animate);
            if (!running || !inView) return;
            const t = clock.getElapsedTime();
            const sp = typeof window.__dnHeroScroll === "function" ? window.__dnHeroScroll() : 0;

            for (let i = 0; i < rPos.count; i++) {
                const x = baseX[i];
                const y = baseY[i];
                // Bold sweeping wave peaks visible clearly left, right & above the mockup
                const z = Math.sin(x * 0.24 + t * 0.85) * 1.45
                    + Math.cos(y * 0.36 + t * 0.65) * 1.05
                    + Math.sin((x - y) * 0.18 - t * 0.48) * 0.85
                    + sp * 1.1;
                rPos.setZ(i, z);
            }
            rPos.needsUpdate = true;

            pulses.forEach((pl) => {
                pl.mesh.position.copy(pl.curve.getPointAt((t * 0.25 + pl.offset) % 1));
            });

            camera.position.x += (pointerX * 1.6 - camera.position.x) * 0.035;
            camera.position.y += (3.8 - pointerY * 0.45 - sp * 1.0 - camera.position.y) * 0.04;
            camera.position.z += (13.5 - sp * 2.4 - camera.position.z) * 0.04;
            camera.lookAt(0, 0.5 + sp * 0.55, 0);

            renderer.render(scene, camera);
        }
        animate();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", () => {
            initTabsAndScroll();
            initThreeWave();
        });
    } else {
        initTabsAndScroll();
        initThreeWave();
    }
})();
