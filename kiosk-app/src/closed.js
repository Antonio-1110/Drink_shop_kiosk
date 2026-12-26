import { translate } from './i18n';

// What a closed shop tells the customer: our own wording for the reasons we know, in the customer's
// language, and the base's own message for any other reason.
export function closedText(lang, { code, message }) {
    const key = `closed.${code}`;
    const own = translate(lang, key);
    return own === key ? (message || translate(lang, 'closed.machine_offline')) : own;
}
