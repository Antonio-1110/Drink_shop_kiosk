// Reads pickup QR codes from the station's camera. Uses the browser's own BarcodeDetector where it
// has one (Chrome on Android and ChromeOS), and the small jsQR library everywhere else. A USB or
// built-in barcode scanner that types the code works without any of this (see PickupStation).

const SCAN_EVERY_MS = 200;

async function makeDetector() {
    if ('BarcodeDetector' in window) {
        try {
            const formats = await window.BarcodeDetector.getSupportedFormats();
            if (formats.includes('qr_code')) {
                const detector = new window.BarcodeDetector({ formats: ['qr_code'] });
                return async (video) => (await detector.detect(video))[0]?.rawValue ?? null;
            }
        } catch {
            // fall through to jsQR
        }
    }
    const { default: jsQR } = await import('jsqr');
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d', { willReadFrequently: true });
    return async (video) => {
        const width = video.videoWidth;
        const height = video.videoHeight;
        if (!width || !height) return null;
        canvas.width = width;
        canvas.height = height;
        context.drawImage(video, 0, 0, width, height);
        const image = context.getImageData(0, 0, width, height);
        return jsQR(image.data, width, height, { inversionAttempts: 'dontInvert' })?.data ?? null;
    };
}

// Starts the camera into `video` and calls onCode(text) for each QR code it sees. Returns a stop
// function. Throws if there's no camera or the browser refused it.
export async function startQrCamera(video, onCode) {
    const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
    });
    let stopped = false;
    let timer = null;
    const stop = () => {
        stopped = true;
        clearTimeout(timer);
        stream.getTracks().forEach((track) => track.stop());
        video.srcObject = null;
    };
    try {
        video.srcObject = stream;
        await video.play();
        const detect = await makeDetector();
        const loop = async () => {
            if (stopped) return;
            try {
                const code = await detect(video);
                if (code && !stopped) onCode(code.trim());
            } catch {
                // a frame that couldn't be read; try the next one
            }
            timer = setTimeout(loop, SCAN_EVERY_MS);
        };
        loop();
    } catch (err) {
        stop();
        throw err;
    }
    return stop;
}
