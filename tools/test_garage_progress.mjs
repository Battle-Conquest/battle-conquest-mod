import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {script, css} from './garage_card_sources.mjs';
const require = createRequire(import.meta.url);
const {chromium} = require(process.env.BC_PLAYWRIGHT_MODULE || 'playwright');
const browser = await chromium.launch({headless: true});
try {
    const page = await browser.newPage({viewport: {width: 1280, height: 720}});
    await page.setContent(`<style>html {font-size:1px} body {margin:0;font-size:14px}
        .QuestCard_base_test {position:absolute;top:40px;right:46px;width:319px;height:160px}
        ${css}</style><div class="QuestCard_base_test"></div>`);
    const cost = await page.evaluate(script => {
        let now = 2000;
        Date.now = () => now;
        window.setInterval = fn => {window.tick = fn; return 1;};
        window.commands = [];
        const choices = Array.from({length: 30}, (_, i) => ({
            key: 'individual:' + i, title: 'Objectif ' + (i + 1), status: 'En cours'}));
        window.payload = {scope: 'A', language: 'fr', linked: true, shown: true, has_data: true,
            choices, selected: choices[26], status: 'En ligne · Mise à jour il y a 20 s',
            labels: {Details: 'Détails', Reload: 'Actualiser', Quests: 'Quêtes', 'Compact mode': 'Mode compact',
                'Closed objectives': 'Objectifs clôturés', Official: 'Officiel', 'MOD ESTIMATE': 'MOD (indicatif)'},
            criteria: [{label: 'Dégâts infligés', target: '100 000', values: {official: '12 465'},
                pending: '+451 en attente', remaining: 'Reste 87 535', percent: 12},
                {label: 'Victoires', target: '10', values: {official: '7'}, remaining: 'Reste 3', percent: 70}]};
        const model = {model: {snapshot: JSON.stringify(payload), onAction: action => commands.push(action)}};
        window.update = patch => {Object.assign(payload, patch); model.model.snapshot = JSON.stringify(payload); tick();};
        window.card = new Function('api', script)({model, report: message => {throw Error(message);}});
        const styles = window.getComputedStyle, bounds = Element.prototype.getBoundingClientRect;
        const counts = {styles: 0, bounds: 0};
        window.getComputedStyle = (...args) => {counts.styles++; return styles(...args);};
        Element.prototype.getBoundingClientRect = function() {counts.bounds++; return bounds.call(this);};
        for (let i = 0; i < 40; i++) {now += 250; tick();}
        window.getComputedStyle = styles;
        Element.prototype.getBoundingClientRect = bounds;
        const observer = new MutationObserver(() => {});
        observer.observe(document.querySelector('.BattleConquestGarage'),
            {childList: true, subtree: true, attributes: true, characterData: true});
        update({status: 'En ligne · Mise à jour il y a 21 s'});
        counts.changes = observer.takeRecords().map(row => row.target.className);
        observer.disconnect();
        return counts;
    }, script);
    console.log('40 stable polls', cost);
    assert.ok(cost.styles <= 110 && cost.bounds <= 80, 'stable geometry reuses the measured layout');
    assert.deepEqual(cost.changes, ['BattleConquestGarage_status']);
    assert.ok(await page.evaluate(() => commands.filter(row => row.action === 'ready').length >= 6));
    await page.evaluate(() => {
        document.querySelector('.QuestCard_base_test').style.top = '50px';
        tick();
    });
    const card = page.locator('.BattleConquestGarage');
    assert.equal((await card.boundingBox()).y, 218, 'an external move invalidates cached placement immediately');
    const normal = await card.boundingBox();
    const compact = card.getByRole('button', {name: 'Mode compact'});
    const bars = card.locator('.BattleConquestGarage_fill');
    assert.deepEqual(await bars.evaluateAll(nodes => nodes.map(n => n.style.width)), ['12%', '70%']);
    assert.ok(await card.getByText('Officiel: 12 465 / 100 000').isVisible());
    assert.ok(await card.getByText('Reste 87 535').isVisible());
    if (process.env.BC_GARAGE_SCREENSHOT) await card.screenshot({path: process.env.BC_GARAGE_SCREENSHOT});
    await compact.focus();
    await page.keyboard.press('Enter');
    assert.deepEqual(await page.evaluate(() => commands.at(-1)), {scope: 'A', action: 'compact', selection: ''});
    await page.evaluate(() => update({compact: true}));
    assert.equal(await compact.getAttribute('aria-pressed'), 'true');
    assert.ok((await card.boundingBox()).height < normal.height - 40);
    assert.ok(await bars.first().isHidden());
    assert.ok(await card.getByText('+451 en attente').isVisible());
    assert.ok(await card.getByText('Officiel: 12 465 / 100 000').isVisible());
    if (process.env.BC_GARAGE_SCREENSHOT) await card.screenshot({path: process.env.BC_GARAGE_SCREENSHOT + '.compact.png'});
    for (const name of ['Détails', 'Actualiser']) await card.getByRole('button', {name}).click();
    assert.deepEqual(await page.evaluate(() => commands.slice(-2).map(row => row.action)), ['details', 'reload']);
    await page.evaluate(() => update({choices: [
        {key: 'individual:7', closed: true, title: 'Saison passée', status: 'Clôturé'}, payload.selected]}));
    const choose = card.locator('.BattleConquestGarage_choose');
    await choose.click();
    const options = page.getByRole('listbox');
    assert.ok(await options.getByText('Objectifs clôturés').isVisible());
    assert.ok(await page.getByRole('option').nth(1).evaluate(el => el === document.activeElement));
    await page.evaluate(() => update({status: 'En ligne · Mise à jour il y a 22 s'}));
    assert.ok(await page.getByRole('option').nth(1).evaluate(el => el === document.activeElement));
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(() => commands.at(-1).selection), 'individual:7');
    await page.evaluate(() => update({scope: 'B', compact: false, choices: [], selected: null, blocked: true,
        criteria: [{label: 'Dégâts', values: {official: '20 + ?', estimate: '50'}, target: '100'}]}));
    assert.ok(await choose.isDisabled());
    assert.equal(await compact.getAttribute('aria-pressed'), 'false');
    assert.equal(await bars.count(), 0);
    assert.ok(await card.getByText('MOD (indicatif): 50 / 100').isVisible());
    assert.equal(await card.getByText('+451 en attente').count(), 0);
    await page.evaluate(() => card.stop());
} finally { await browser.close(); }
