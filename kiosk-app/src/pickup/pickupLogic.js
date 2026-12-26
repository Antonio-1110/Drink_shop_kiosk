// What the base's pickup replies mean for the customer at the pickup station.

// what each refusal by the base means for the customer: [tone, collect.* text name, text override]
const FAILURES = {
    not_ready: ['warn', 'notReady'],
    already_collected: ['warn', 'already'],
    not_found: ['error', 'notFound'],
};

export function describeFailure(err) {
    if (err.status === 429) return { tone: 'warn', title: 'collect.tooManyTitle', text: 'collect.tooManyText' };
    if (err.offline) return { tone: 'error', title: 'offline.title', text: 'collect.errorText' };
    const [tone, name, textName = name] = FAILURES[err.code] ?? ['error', 'error'];
    return { tone, title: `collect.${name}Title`, text: `collect.${textName}Text` };
}

// one result for the customer from the locker requests: opening while any is waiting, open once
// one has opened, failed when all failed
export function lockerPhase(unlocks) {
    if (unlocks.some((u) => u.status === 'opened')) return 'open';
    if (unlocks.some((u) => u.status === 'pending')) return 'opening';
    return 'failed';
}
