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
            choices, selected: choices[26], status: 'En ligne · 20 s',
            labels: {Details: 'Détails', Reload: 'Actualiser', Quests: 'Quêtes', 'Compact mode': 'Mode compact'},
            criteria: [{label: 'Dégâts infligés', target: 100000, values: {official: '12465 (+451)'}},
                {label: 'Victoires', target: 10, values: {official: '7'}}]};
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
        update({status: 'En ligne · 21 s'});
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
    await page.evaluate(() => card.stop());
} finally { await browser.close(); }
