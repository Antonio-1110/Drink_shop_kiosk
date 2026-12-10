import { useMemo, useState } from 'react';
import { LanguageContext } from '../i18n';
import PickupStation from './PickupStation';

// English / 中文 for the station; back to English after each customer (PickupStation's reset)
function PickupApp() {
    const [lang, setLang] = useState('en');
    const language = useMemo(() => ({ lang, setLang }), [lang]);
    return (
        <LanguageContext.Provider value={language}>
            <PickupStation />
        </LanguageContext.Provider>
    );
}

export default PickupApp;
