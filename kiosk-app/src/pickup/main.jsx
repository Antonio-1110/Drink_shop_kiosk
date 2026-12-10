// The pickup station's own page (pickup.html), separate from the ordering kiosk: it runs on the
// screen beside the locker wall. Shares the kiosk's look, text and API calls.
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '../index.css';
import '../App.css';
import '../pages/CollectPage.css';
import PickupApp from './PickupApp';

createRoot(document.getElementById('root')).render(
    <StrictMode>
        <PickupApp />
    </StrictMode>,
);
