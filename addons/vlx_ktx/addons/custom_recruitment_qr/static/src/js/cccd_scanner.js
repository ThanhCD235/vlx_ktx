/** @odoo-module **/

// ─── Polyfill cho Zalo browser: ngăn ReferenceError / TypeError 'zaloJSV2.xxx is not a function' ──
// Dùng Proxy để trả về hàm rỗng (no-op) cho BẤT KỲ method nào Zalo browser cố gọi.
if (typeof window !== 'undefined' && typeof window.zaloJSV2 === 'undefined') {
    window.zaloJSV2 = new Proxy({}, {
        get: function(target, prop) {
            if (prop in target) return target[prop];
            return function() {};  // no-op cho mọi method call như zalo_h5_event_handler(...)
        }
    });
}

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, useState, onWillUnmount, onMounted, useRef } from "@odoo/owl";

// ─── Hằng số ───────────────────────────────────────────────────────────────
const FALLBACK_BTN_MS = 15000;  // 15s hiện nút chụp ảnh
const ZOOM_DELAY_MS   = 3500;   // 3.5s tự động zoom thêm
const ZOOM_STEP       = 0.3;
const MAX_ZOOM        = 2.2;
const ROI_RATIO       = 0.65;   // 65% trung tâm cho Pass 1

export class CCCDScannerAction extends Component {
    static template = "custom_recruitment_qr.CCCDScannerAction";

    setup() {
        this.action = useService("action");
        this.orm    = useService("orm");

        this.state = useState({
            scanning:        true,
            error:           null,
            showFallbackBtn: false,
            statusText:      "Đang khởi động camera...",
            locked:          false,
            torchOn:         false,
            torchSupported:  false,
        });

        this.videoRef  = useRef("video");
        this.canvasRef = useRef("canvas");   // canvas ẨN để decode

        this._stream        = null;
        this._videoTrack    = null;
        this._rafHandle     = null;
        this._scanning      = false;       // cờ nội bộ tránh race condition
        this._currentZoom   = 1.0;
        this._zoomTimer     = null;
        this._fallbackTimer = null;
        this._framePass     = 0;
        this._barcodeDetector = null;
        this._jsQRLoaded    = false;
        this._processing    = false;       // tránh decode cùng lúc

        // Xử lý điện thoại tắt/bật màn hình
        this._onVisibilityChange = () => {
            if (document.hidden) {
                // Màn hình tắt: dừng vòng quét để tránh crash
                this._scanning = false;
                if (this._rafHandle) {
                    cancelAnimationFrame(this._rafHandle);
                    this._rafHandle = null;
                }
            } else if (this.state.scanning && !this.state.locked) {
                // Màn hình bật lại: khởi động lại vòng quét
                this._scanning = true;
                this._startScanLoop();
            }
        };
        document.addEventListener('visibilitychange', this._onVisibilityChange);

        onMounted(() => this._init());
        onWillUnmount(() => {
            document.removeEventListener('visibilitychange', this._onVisibilityChange);
            this._destroy();
        });
    }

    // ─────────────────────────────────────────────────────────────────────────
    // Khởi tạo
    // ─────────────────────────────────────────────────────────────────────────

    async _init() {
        // Khởi tạo BarcodeDetector ngay nếu trình duyệt hỗ trợ
        if (typeof BarcodeDetector !== "undefined") {
            try {
                this._barcodeDetector = new BarcodeDetector({
                    formats: ["qr_code", "pdf417", "data_matrix", "code_128"]
                });
            } catch (e) {
                this._barcodeDetector = null;
            }
        }

        // Tải jsQR ngay từ đầu (không chờ lỗi)
        this._loadJsQR();

        // Khởi động camera
        await this._startCamera();
        if (this._stream) {
            this._startScanLoop();
            this._scheduleZoom();
            this._scheduleFallback();
        }
    }

    _loadJsQR() {
        if (typeof jsQR !== "undefined") { this._jsQRLoaded = true; return; }
        const s = document.createElement("script");
        s.src = "https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.min.js";
        s.onload = () => { this._jsQRLoaded = true; };
        document.head.appendChild(s);
    }

    _destroy() {
        this._scanning = false;
        if (this._rafHandle) { cancelAnimationFrame(this._rafHandle); this._rafHandle = null; }
        clearTimeout(this._zoomTimer);
        clearTimeout(this._fallbackTimer);
        this._stopCamera();
    }

    // ─────────────────────────────────────────────────────────────────────────
    // Camera
    // ─────────────────────────────────────────────────────────────────────────

    async _startCamera() {
        try {
            this._stream = await navigator.mediaDevices.getUserMedia({
                video: {
                    facingMode: { ideal: "environment" },
                    width:      { ideal: 1920 },
                    height:     { ideal: 1080 },
                    frameRate:  { ideal: 30 },
                }
            });

            const video = this.videoRef.el;
            if (!video) return;
            video.srcObject = this._stream;
            await video.play();

            this._videoTrack = this._stream.getVideoTracks()[0];

            // Kiểm tra torch
            if (this._videoTrack) {
                try {
                    const caps = this._videoTrack.getCapabilities ? this._videoTrack.getCapabilities() : {};
                    if (caps.torch) this.state.torchSupported = true;
                } catch (e) {}
            }

            this.state.statusText = "Đưa mã QR CCCD vào khung...";
        } catch (err) {
            this.state.error    = "Không thể truy cập camera: " + err.message;
            this.state.scanning = false;
        }
    }

    _stopCamera() {
        // Phải dùng .catch() vì applyConstraints trả về Promise
        // (try/catch thông thường không bắt được async rejection)
        if (this._videoTrack && this.state.torchOn) {
            this._videoTrack.applyConstraints({ advanced: [{ torch: false }] }).catch(() => {});
        }
        if (this._stream) {
            this._stream.getTracks().forEach(t => { try { t.stop(); } catch (_) {} });
            this._stream = null;
            this._videoTrack = null;
        }
        const video = this.videoRef && this.videoRef.el;
        if (video) { try { video.srcObject = null; } catch (_) {} }
    }

    async toggleTorch() {
        if (!this._videoTrack || !this.state.torchSupported) return;
        try {
            const next = !this.state.torchOn;
            await this._videoTrack.applyConstraints({ advanced: [{ torch: next }] });
            this.state.torchOn = next;
        } catch (e) {}
    }

    async _applyZoom(zoom) {
        if (!this._videoTrack) return;
        try {
            const caps = this._videoTrack.getCapabilities ? this._videoTrack.getCapabilities() : {};
            if (caps.zoom) {
                const clamped = Math.min(zoom, caps.zoom.max || MAX_ZOOM);
                await this._videoTrack.applyConstraints({ advanced: [{ zoom: clamped }] });
                this._currentZoom = clamped;
            }
        } catch (e) {}
    }

    _scheduleZoom() {
        this._zoomTimer = setTimeout(async () => {
            if (!this._scanning) return;
            if (this._currentZoom < MAX_ZOOM) {
                const nz = parseFloat((this._currentZoom + ZOOM_STEP).toFixed(1));
                await this._applyZoom(nz);
                this.state.statusText = `Zoom x${this._currentZoom.toFixed(1)} — giữ yên thẻ...`;
                this._scheduleZoom();
            }
        }, ZOOM_DELAY_MS);
    }

    _scheduleFallback() {
        this._fallbackTimer = setTimeout(() => {
            if (this.state.scanning) this.state.showFallbackBtn = true;
        }, FALLBACK_BTN_MS);
    }

    // ─────────────────────────────────────────────────────────────────────────
    // Scan Loop — requestAnimationFrame, không Worker
    // ─────────────────────────────────────────────────────────────────────────

    _startScanLoop() {
        this._scanning = true;
        const loop = () => {
            if (!this._scanning) return;
            this._rafHandle = requestAnimationFrame(loop);
            this._scanFrame();
        };
        this._rafHandle = requestAnimationFrame(loop);
    }

    _scanFrame() {
        if (this._processing || !this._scanning) return;

        const video  = this.videoRef && this.videoRef.el;
        if (!video || video.readyState < 2 || video.paused) return;

        const vw = video.videoWidth;
        const vh = video.videoHeight;
        if (!vw || !vh) return;

        // ── FastPath: BarcodeDetector trực tiếp trên video (0 overhead) ─────
        if (this._barcodeDetector) {
            this._processing = true;
            this._barcodeDetector.detect(video).then((barcodes) => {
                this._processing = false;
                if (barcodes.length > 0 && this._scanning) {
                    this._handleScanResult(barcodes[0].rawValue);
                }
            }).catch(() => {
                this._processing = false;
                // BarcodeDetector thất bại, sẽ dùng jsQR ở lần sau
            });
            return;
        }

        // ── Fallback: jsQR qua Canvas ẩn ─────────────────────────────────
        if (!this._jsQRLoaded) return;  // chờ jsQR load

        const canvas = this.canvasRef && this.canvasRef.el;
        if (!canvas) return;

        // Double-pass: xen kẽ ROI trung tâm và full frame
        this._framePass = (this._framePass + 1) % 2;

        let sx = 0, sy = 0, sw = vw, sh = vh;
        if (this._framePass === 0) {
            // ROI trung tâm — nhẹ hơn
            const roiS = Math.min(vw, vh) * ROI_RATIO;
            sx = (vw - roiS) / 2 | 0;
            sy = (vh - roiS) / 2 | 0;
            sw = roiS | 0;
            sh = roiS | 0;
        }

        const scale = Math.min(1, 640 / sw);  // giới hạn max 640px để jsQR không chậm
        const dw = (sw * scale) | 0;
        const dh = (sh * scale) | 0;

        canvas.width  = dw;
        canvas.height = dh;
        const ctx = canvas.getContext("2d", { willReadFrequently: true });

        // Áp dụng filter grayscale+contrast để jsQR decode nhanh hơn
        ctx.filter = "grayscale(100%) contrast(180%)";
        ctx.drawImage(video, sx, sy, sw, sh, 0, 0, dw, dh);
        ctx.filter = "none";

        this._processing = true;
        const imageData = ctx.getImageData(0, 0, dw, dh);
        const code = jsQR(imageData.data, dw, dh, { inversionAttempts: "attemptBoth" });
        this._processing = false;

        if (code && this._scanning) {
            this._handleScanResult(code.data);
        }
    }

    // ─────────────────────────────────────────────────────────────────────────
    // Xử lý kết quả
    // ─────────────────────────────────────────────────────────────────────────

    async _handleScanResult(decodedText) {
        if (!this._scanning) return;
        this._scanning = false;

        // Dừng vòng lặp
        if (this._rafHandle) { cancelAnimationFrame(this._rafHandle); this._rafHandle = null; }
        clearTimeout(this._zoomTimer);
        clearTimeout(this._fallbackTimer);

        // Cập nhật UI lock-on
        this.state.locked    = true;
        this.state.scanning  = false;
        this.state.statusText = "✅ Đã nhận diện! Đang xử lý...";

        this._stopCamera();

        const activeId = (this.props.action.context && this.props.action.context.active_id) || null;

        try {
            const resultAction = await this.orm.call("hr.job", "process_cccd_data", [activeId, decodedText]);
            this.action.doAction({ type: "ir.actions.act_window_close" });
            if (resultAction) {
                this.action.doAction(resultAction);
            }
        } catch (error) {
            let errorMsg = error.message || "Lỗi không xác định";
            if (error.data && error.data.message) errorMsg = error.data.message;
            this.state.error    = "Lỗi xử lý: " + errorMsg;
            this.state.locked   = false;
            this.state.scanning = true;
            this._scanning      = true;
            await this._startCamera();
            this._startScanLoop();
        }
    }

    // ─────────────────────────────────────────────────────────────────────────
    // Fallback: chụp/chọn ảnh
    // ─────────────────────────────────────────────────────────────────────────

    enableFileScan() {
        this._scanning = false;
        if (this._rafHandle) { cancelAnimationFrame(this._rafHandle); this._rafHandle = null; }
        this._stopCamera();
        clearTimeout(this._zoomTimer);
        this.state.showFallbackBtn = false;
        this.state.statusText      = "Chọn hoặc chụp ảnh thẻ CCCD...";

        const loadLib = typeof Html5QrcodeScanner !== "undefined"
            ? Promise.resolve()
            : new Promise((res, rej) => {
                const s = document.createElement("script");
                s.src = "https://unpkg.com/html5-qrcode";
                s.onload = res; s.onerror = rej;
                document.head.appendChild(s);
            });

        loadLib.then(() => {
            const scanner = new Html5QrcodeScanner("qr-file-reader", {
                fps: 10,
                qrbox: { width: 300, height: 300 },
                supportedScanTypes: [window.Html5QrcodeScanType.SCAN_TYPE_FILE],
            }, false);
            scanner.render(
                (text) => {
                    scanner.clear().catch(() => {});
                    // Đặt lại _scanning = true để _handleScanResult không bị return sớm
                    // (enableFileScan đã đặt _scanning = false để dừng camera loop)
                    this._scanning = true;
                    this._handleScanResult(text);
                },
                () => {}
            );
        }).catch(() => {
            this.state.error = "Không thể tải thư viện quét. Kiểm tra mạng và thử lại.";
        });
    }

    // ─────────────────────────────────────────────────────────────────────────
    // Đóng
    // ─────────────────────────────────────────────────────────────────────────

    closeScanner() {
        this._destroy();
        this.action.doAction({ type: "ir.actions.act_window_close" });
    }
}

registry.category("actions").add("custom_recruitment_qr.cccd_scanner_action", CCCDScannerAction);
