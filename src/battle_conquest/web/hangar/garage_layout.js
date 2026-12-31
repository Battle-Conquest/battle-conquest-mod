// Concatenated with garage.js so the column and the card share one lifetime.
const parked = new Map();
let heldChat = null, lastLayout = null, lastCheck = 0;

function move(item, parent, before = null) {
    // Moving a live input can drop focus; keep Unicum's draft and keyboard use.
    const focused = item.contains(document.activeElement) ? document.activeElement : null;
    parent.insertBefore(item, before);
    if (focused && document.activeElement !== focused) focused.focus();
}
function restore(item) {
    const anchor = parked.get(item);
    if (item.parentNode === column && anchor.parentNode) move(item, anchor.parentNode, anchor);
    if (anchor.parentNode) anchor.parentNode.removeChild(anchor);
    parked.delete(item);
}
function detachChat(event) {
    // Unicum reads its viewport rectangle at mouse-down and commits the final
    // rectangle at mouse-up. Release before that sequence, even for a quick drag.
    for (const item of parked.keys()) {
        if (!item.classList.contains('UnicumTwitchPanel')) continue;
        for (const selector of ['.UnicumTwitchPanel_header', '.UnicumTwitchPanel_grip']) {
            const handle = item.querySelector(selector);
            if (handle && handle.contains(event.target)) { heldChat = item; lastLayout = null; restore(item); return; }
        }
    }
}
function releaseChat() { heldChat = null; }
function releaseColumn() {
    lastLayout = null;
    for (const item of Array.from(parked.keys())) restore(item);
    if (root.parentNode === column) move(root, document.body);
    if (column.parentNode) column.parentNode.removeChild(column);
}
function shareColumn(items, top, right, width, room) {
    for (const item of Array.from(parked.keys())) {
        if (!items.includes(item)) restore(item);
    }
    column.style.top = `${top}rem`;
    column.style.right = `${right}rem`;
    column.style.width = `${Math.max(width, ...items.map(item => toRem(item.getBoundingClientRect().width)))}rem`;
    column.style.maxHeight = `${room}rem`;
    if (!column.parentNode) document.body.appendChild(column);
    if (root.parentNode !== column) move(root, column, column.firstChild);
    items.forEach((item, index) => {
        if (!parked.has(item)) {
            const anchor = document.createComment('Battle-Conquest: original widget position');
            item.parentNode.insertBefore(anchor, item);
            parked.set(item, anchor);
        }
        const before = column.children[index + 1] || null;
        if (before !== item) move(item, column, before);
    });
}
function columnFloor() {
    const carousel = document.querySelector('[class*="Page_carousel"]');
    if (carousel && shown(carousel)) {
        const rect = carousel.getBoundingClientRect();
        if (rect.height > 0 && rect.top > 0) return Math.min(window.innerHeight, rect.top);
    }
    return window.innerHeight;
}
function placement() {
    if (root.style.display === 'none') { releaseColumn(); return true; }
    const cards = Array.from(document.querySelectorAll('[class*="QuestCard_base"], [class*="PersonalMissionCard_base"]'))
        .filter(shown).map(item => item.getBoundingClientRect())
        .filter(rect => rect.height > 0 && rect.left > window.innerWidth / 2);
    let top = 180, right = 46, width = 319;
    if (cards.length) {
        top = Math.max(...cards.map(rect => rect.bottom)) + 8;
        const rect = cards[0];
        right = Math.round(toRem(window.innerWidth - rect.right));
        width = Math.round(toRem(rect.width));
        // Borrow geometry only: the game's decor can remove our dark background.
    }
    const topRem = Math.round(toRem(top));
    const room = Math.max(0, Math.floor(toRem(columnFloor() - 16) - topRem));
    // Only the shared column overrides geometry. Never write another mod's
    // inline styles or preferences; its own periodic layout keeps running.
    const geometry = [innerWidth, innerHeight, toRem(1), topRem, right, width, room, options.style.display];
    const items = Array.from(document.querySelectorAll('.UnicumAccountCard, .UnicumTwitchPanel:not(.UnicumTwitchPanel__windowed)')).filter(item => {
        if (!shown(item) || item === heldChat) return false;
        if (item.classList.contains('UnicumTwitchPanel')
                && (item.classList.contains('UnicumTwitchPanel__dragging') || (item.style.left && item.style.left !== 'auto'))) return false;
        const rect = item.getBoundingClientRect();
        geometry.push(item, rect.width, rect.height);
        return rect.width > 0 && rect.height > 0 && toRem(rect.right) > toRem(window.innerWidth) - right - width
            && toRem(rect.left) < toRem(window.innerWidth) - right
            && (parked.has(item) || (rect.bottom > 0 && rect.top < window.innerHeight));
    }).sort((a, b) => Number(b.classList.contains('UnicumAccountCard')) - Number(a.classList.contains('UnicumAccountCard')));
    // Check foreign geometry on every poll. Remeasure our own chrome periodically
    // even without a new snapshot, e.g. after the garage font finishes loading.
    geometry.push(...items);
    const now = Date.now();
    if (lastLayout && now - lastCheck < 2000 && now >= lastCheck && geometry.length === lastLayout.length
            && geometry.every((value, i) => value === lastLayout[i])
            // Unicum can reattach the same widget without resizing it.
            && (!layoutAvailable || items.every((item, i) => column.children[i + 1] === item))) return false;
    root.style.width = `${width}rem`;
    const style = getComputedStyle(root);
    const box = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom)
        + parseFloat(style.borderTopWidth) + parseFloat(style.borderBottomWidth);
    layoutAvailable = room >= toRem(box + heading.getBoundingClientRect().height);
    root.style.visibility = layoutAvailable ? '' : 'hidden';
    if (items.length && layoutAvailable) {
        shareColumn(items, topRem, right, width, room);
        root.style.top = root.style.right = '';
    } else {
        releaseColumn();
        root.style.top = `${topRem}rem`;
        root.style.right = `${right}rem`;
    }
    // Use all available height before shrinking the content. The shared column
    // keeps longer Unicum layouts reachable without reserving their full height.
    const cardRoom = room;
    root.style.maxHeight = `${cardRoom}rem`;
    // Keep the usual inner scroller while the controls and a useful content
    // viewport fit. In a short slot the whole card scrolls, including actions.
    let chrome = box;
    for (const item of [heading, footer, status]) {
        const part = getComputedStyle(item);
        if (part.display !== 'none') chrome += item.getBoundingClientRect().height
            + parseFloat(part.marginTop) + parseFloat(part.marginBottom);
    }
    const scrollCard = cardRoom < toRem(chrome) + 80;
    if (root.classList.contains('BattleConquestGarage__scrollCard') !== scrollCard) {
        root.classList.toggle('BattleConquestGarage__scrollCard', scrollCard);
        root.scrollTop = 0;
    }
    lastLayout = geometry;
    lastCheck = now;
    return true;
}
