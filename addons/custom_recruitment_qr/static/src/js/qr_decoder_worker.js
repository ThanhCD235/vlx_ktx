/**
 * QR Decoder Web Worker
 * Runs BarcodeDetector or jsQR in a separate thread to avoid blocking the main UI.
 * 
 * Messages received: { type: 'decode', imageData: ImageData, width, height }
 * Messages sent:     { type: 'result', text: string } | { type: 'fail' }
 */

let barcodeDetector = null;

// Khởi tạo BarcodeDetector nếu hỗ trợ
if (typeof BarcodeDetector !== 'undefined') {
    try {
        barcodeDetector = new BarcodeDetector({ formats: ['qr_code', 'pdf417', 'data_matrix'] });
    } catch (e) {
        barcodeDetector = null;
    }
}

self.onmessage = async function (event) {
    const { imageData, width, height } = event.data;

    // --- BarcodeDetector path (nhanh nhất, chỉ hoạt động trên OffscreenCanvas) ---
    if (barcodeDetector && typeof OffscreenCanvas !== 'undefined') {
        try {
            const oc = new OffscreenCanvas(width, height);
            const ctx = oc.getContext('2d');
            ctx.putImageData(imageData, 0, 0);
            const barcodes = await barcodeDetector.detect(oc);
            if (barcodes.length > 0) {
                self.postMessage({ type: 'result', text: barcodes[0].rawValue });
                return;
            }
        } catch (e) {
            // Tiếp tục fallback
        }
    }

    // --- jsQR path (fallback thuần JS) ---
    // jsQR cần được import ở đây. Ta dùng importScripts vì Worker không hỗ trợ ES module mặc định
    if (typeof jsQR === 'undefined') {
        try {
            importScripts('https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js');
        } catch(e) {
            self.postMessage({ type: 'fail' });
            return;
        }
    }

    try {
        const code = jsQR(imageData.data, width, height, { inversionAttempts: 'dontInvert' });
        if (code) {
            self.postMessage({ type: 'result', text: code.data });
        } else {
            self.postMessage({ type: 'fail' });
        }
    } catch (e) {
        self.postMessage({ type: 'fail' });
    }
};
