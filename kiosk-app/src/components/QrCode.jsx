import React, { useEffect, useState } from 'react';
import QRCode from 'qrcode';

// Draws `text` as a QR code image. Nothing shows until it is drawn.
function QrCode({ text, className, alt }) {
    const [src, setSrc] = useState(null);
    useEffect(() => {
        let cancelled = false;
        QRCode.toDataURL(text, { margin: 1, width: 560, errorCorrectionLevel: 'M' })
            .then((url) => { if (!cancelled) setSrc(url); })
            .catch(() => { if (!cancelled) setSrc(null); });
        return () => { cancelled = true; };
    }, [text]);
    return src ? <img className={className} src={src} alt={alt} /> : <div className={className} aria-hidden="true" />;
}

export default QrCode;
