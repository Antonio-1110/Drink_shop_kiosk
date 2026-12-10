// What the backend's pickup replies mean for the customer at the pickup station.

// what each backend refusal means for the customer: [tone, collect.* text name, text override]
const FAILURES = {
    not_paid: ['warn', 'notPaid'],
    cancelled: ['warn', 'cancelled'],
    preparing: ['warn', 'preparing'],
    failed: ['error', 'failed'],
    refunding: ['error', 'failed', 'refunding'],
    already_collected: ['warn', 'already'],
    not_found: ['error', 'notFound'],
};

export function describeFailure(err) {
    if (err.status === 429) return { tone: 'warn', title: 'collect.tooManyTitle', text: 'collect.tooManyText' };
    if (err.offline) return { tone: 'error', title: 'offline.title', text: 'collect.errorText' };
    const [tone, name, textName = name] = FAILURES[err.data?.reason] ?? ['error', 'error'];
    return { tone, title: `collect.${name}Title`, text: `collect.${textName}Text` };
}

// one result for the customer from the locker requests: opening while any is waiting, open once
// one has opened, failed when all failed
export function lockerPhase(unlocks) {
    if (unlocks.some((u) => u.status === 'OPENED')) return 'open';
    if (unlocks.some((u) => u.status === 'PENDING')) return 'opening';
    return 'failed';
}
