import assert from 'node:assert/strict';
import {script, css as cardCss} from './garage_card_sources.mjs';
import {createRequire} from 'node:module';
import {checkPlacement} from './garage_card_placement.mjs';
import {checkFloor} from './garage_card_floor.mjs';
import {checkUnicum} from './garage_card_unicum.mjs';
const require = createRequire(import.meta.url);
const {chromium} = require(process.env.BC_PLAYWRIGHT_MODULE || 'playwright');
// Gameface ignores outline properties; Chromium must not hide that limitation.
const css = cardCss
    .replace(/\boutline(?:-[a-z]+)?\s*:[^;}]+;?/g, '');
const browser = await chromium.launch({headless: true});
let scenarios = 0;
try {
    for (const native of [true, false]) for (const language of ['en', 'fr']) for (const [width, height] of [[1280, 720], [1920, 1080], [2560, 1440]]) {
        const page = await browser.newPage({viewport: {width, height}});
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        await page.setContent(`<style>html {font-size:1px} body {margin:0;font-size:14px}
            .QuestCard_base_a {position:absolute;top:40px;right:46px;width:319px;height:160px}
            .UnicumAccountCard {position:absolute;top:208px;right:46px;width:319px;height:55px}
            .UnicumTwitchPanel {position:absolute;top:271px;right:46px;width:319px;height:140px}
            .Card_ab12 {background:transparent;font-weight:bold}
            /* Reproduce native control text staying black despite button CSS. */
            button {color:black !important}
            ${css}</style>${native ? '<div class="QuestCard_base_a Card_ab12"><div class="Card_border_ab12"></div></div>' : ''}
            <div class="UnicumAccountCard">Unicum</div><div class="UnicumTwitchPanel">Chat</div>`);
        await page.evaluate(({script, language}) => {
            window.commands = [];
            // A periodic heartbeat can land between a click and its assertion.
            window.lastAction = () => commands.filter(item => item.action !== 'ready').at(-1);
            const labels = language === 'fr' ? {'Details': 'Détails', 'Close': 'Fermer', 'Settings': 'Réglages',
                'Open Battle-Conquest in your browser': 'Ouvrir Battle-Conquest dans votre navigateur',
                'Account: confirm in your browser': 'Compte : confirmez dans le navigateur',
                'Choose a quest': 'Choisir une quête', 'Link my account': 'Lier mon compte', 'MOD ESTIMATE': 'MOD (indicatif)',
                'Reload': 'Actualiser'} : {};
            window.payload = {scope: 'A', shown: true, linked: false, running: false, labels,
                link_info: language === 'fr'
                    ? 'Dès votre confirmation, le mod envoie depuis le garage les résultats des modes suivis par le site. La pause dans les réglages du mod conserve les rapports en attente. Sans ce menu, révoquez l’accès sur le site.'
                    : 'After you confirm, the mod sends battle results from the garage for modes the site tracks. Pausing in mod settings keeps queued reports. Without the menu, revoke access on the site.',
                selected: null, choices: [], automatic: false, criteria: [], status: 'Online', has_data: false};
            window.model = {model: {snapshot: JSON.stringify(window.payload), onAction: action => window.commands.push(action)}};
            window.card = new Function('api', script)({model: window.model, report: message => {throw new Error(message);}});
            window.update = patch => {Object.assign(window.payload, patch); window.model.model.snapshot = JSON.stringify(window.payload);};
            window.interference = setInterval(() => {
                document.querySelector('.UnicumAccountCard').style.top = '208rem';
                document.querySelector('.UnicumTwitchPanel').style.top = '271rem';
            }, 250);
        }, {script, language});
        const card = page.locator('.BattleConquestGarage');
        await card.waitFor({state: 'visible'});
        assert.deepEqual(await card.evaluate(el => {
            const style = getComputedStyle(el);
            return [style.backgroundColor, style.fontSize, style.fontWeight, el.classList.contains('Card_ab12')];
        }), ['rgba(23, 23, 23, 0.95)', '16px', '400', false]);
        const settings = card.getByRole('button', {name: language === 'fr' ? 'Réglages' : 'Settings', exact: true});
        const siteLabel = language === 'fr' ? 'Ouvrir Battle-Conquest dans votre navigateur' : 'Open Battle-Conquest in your browser';
        const website = card.getByRole('button', {name: siteLabel, exact: true});
        assert.equal(await website.getAttribute('title'), siteLabel);
        assert.equal(await website.locator('svg[aria-hidden="true"] path').count(), 1);
        assert.ok(await card.locator('.BattleConquestGarage_heading').evaluate(el => el.scrollWidth <= el.clientWidth));
        await website.click();
        assert.deepEqual(await page.evaluate(() => lastAction()), {action: 'website', selection: '', scope: 'A'});
        assert.equal(await settings.locator('svg[aria-hidden="true"] path').count(), 1);
        const titleColor = await card.locator('.BattleConquestGarage_title').evaluate(el => getComputedStyle(el).color);
        assert.equal(titleColor, 'rgb(230, 226, 216)');
        assert.equal(await settings.locator('svg path').evaluate(el => getComputedStyle(el).fill), titleColor);
        assert.equal(await website.locator('svg path').evaluate(el => getComputedStyle(el).fill), titleColor);
        await settings.click();
        assert.equal(await page.evaluate(() => lastAction().action), 'settings');
        const info = card.getByText(await page.evaluate(() => payload.link_info), {exact: true});
        const linkButton = card.getByText(language === 'fr' ? 'Lier mon compte' : 'Link my account', {exact: true});
        assert.ok(await info.isVisible());
        assert.ok(await info.evaluate(el => el.scrollWidth <= el.clientWidth));
        const box = await info.boundingBox();
        assert.ok(box.y + box.height <= (await linkButton.boundingBox()).y);
        await linkButton.click();
        assert.equal(await page.evaluate(() => lastAction().action), 'link');
        await page.evaluate(() => update({running: true}));
        await card.getByText(language === 'fr' ? 'Compte : confirmez dans le navigateur' : 'Account: confirm in your browser', {exact: true}).waitFor();
        assert.ok(await info.isHidden());
        await page.evaluate(() => update({linked: true, running: false, has_data: true,
            selected: {key: 'individual:1', title: '<script>quest</script>'},
            choices: [{key: 'individual:1', title: '<script>quest</script>', status: 'active'}, {key: 'session:2', title: 'Finished challenge', status: 'settled'}],
            criteria: Array.from({length: 9}, (_, i) => ({label: `Objective ${i}`, target: 100,
                values: i === 0 ? {official: '20 + ?', estimate: 'Unavailable'} : {official: i === 1 ? '100 (+25)' : String(i)}}))}));
        await page.waitForFunction(() => document.querySelectorAll('.BattleConquestGarage_metric').length === 9);
        await settings.focus();
        await page.keyboard.press('Shift+Tab');
        assert.equal(await website.evaluate(el => document.activeElement === el && getComputedStyle(el).borderTopColor),
            'rgb(234, 197, 110)');
        await page.keyboard.press('Enter');
        assert.equal(await page.evaluate(() => lastAction().action), 'website');
        assert.ok(await info.isHidden());
        assert.equal(await card.locator('script').count(), 0);
        assert.match(await card.textContent(), /20 \+ \?/);
        assert.match(await card.textContent(), /Official: 100 \(\+25\) \/ 100/);
        assert.equal(await card.locator('.BattleConquestGarage_estimate').count(), 1);
        assert.deepEqual(await card.locator('.BattleConquestGarage_metric strong').evaluateAll(items =>
            items.map(el => getComputedStyle(el).fontWeight)), Array(9).fill('400'));
        for (const button of await card.getByRole('button').all()) {
            if (await button.isVisible()) assert.equal(await button.locator('.BattleConquestGarage_buttonText')
                .evaluate(el => getComputedStyle(el).color), titleColor);
        }
        await page.waitForTimeout(550);
        const positions = await page.evaluate(() => {
            const rect = selector => {const r = document.querySelector(selector).getBoundingClientRect(); return {top: r.top, bottom: r.bottom};};
            return [rect('.BattleConquestGarage'), rect('.UnicumAccountCard'), rect('.UnicumTwitchPanel')];
        });
        assert.ok(positions[0].bottom + 7 <= positions[1].top, JSON.stringify(positions));
        assert.ok(positions[1].bottom + 7 <= positions[2].top, JSON.stringify(positions));
        assert.ok(positions[0].bottom <= height, JSON.stringify(positions));
        assert.equal(positions[0].top, native ? 208 : 180, 'Battle-Conquest stays directly below the missions');
        if (height === 720) {
            assert.equal(await card.locator('.BattleConquestGarage_content').evaluate(el => el.scrollHeight > el.clientHeight), true);
        }
        await card.locator('.BattleConquestGarage_choose').click();
        assert.deepEqual(await page.getByRole('option').locator('.BattleConquestGarage_buttonText')
            .evaluateAll(items => items.map(el => getComputedStyle(el).color)),
            Array(3).fill(titleColor));
        assert.ok(await page.getByRole('option', {selected: true}).evaluate(el => el === document.activeElement));
        await page.keyboard.press('ArrowDown');
        await page.keyboard.press('Enter');
        assert.equal(await page.evaluate(() => lastAction().selection), 'session:2');
        for (const [name, action] of [[language === 'fr' ? 'Détails' : 'Details', 'details'],
                                      [language === 'fr' ? 'Actualiser' : 'Reload', 'reload']]) {
            const button = card.getByRole('button', {name, exact: true});
            await button.hover();
            const hovered = await button.evaluate(el => getComputedStyle(el).backgroundColor);
            assert.equal(await button.locator('.BattleConquestGarage_buttonText').evaluate(el => getComputedStyle(el).color), titleColor);
            assert.equal(hovered, 'rgb(57, 56, 50)');
            const before = await page.evaluate(action => commands.filter(item => item.action === action).length, action);
            for (let click = 0; click < 2; click++) {
                await page.mouse.down();
                assert.equal(await button.evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(81, 75, 59)');
                assert.equal(await button.locator('.BattleConquestGarage_buttonText').evaluate(el => getComputedStyle(el).color), titleColor);
                await page.mouse.up();
                assert.equal(await button.evaluate(el => getComputedStyle(el).backgroundColor), hovered);
            }
            assert.equal(await page.evaluate(action => commands.filter(item => item.action === action).length, action), before + 2);
        }
        await page.mouse.move(0, 0);
        await card.getByRole('button', {name: language === 'fr' ? 'Détails' : 'Details', exact: true}).focus();
        await page.keyboard.press('Tab');
        const reload = card.getByRole('button', {name: language === 'fr' ? 'Actualiser' : 'Reload', exact: true});
        assert.equal(await reload.evaluate(el => document.activeElement === el), true);
        assert.deepEqual(await reload.evaluate(el => {
            const style = getComputedStyle(el);
            return [style.borderTopColor, style.boxShadow, style.backgroundColor];
        }), ['rgb(234, 197, 110)', 'rgb(234, 197, 110) 0px 0px 0px 1px inset', 'rgb(36, 35, 31)']);
        for (const key of ['Enter', 'Space']) {
            const before = await page.evaluate(() => commands.filter(item => item.action === 'reload').length);
            await page.keyboard.press(key);
            assert.equal(await page.evaluate(() => commands.filter(item => item.action === 'reload').length), before + 1);
            assert.equal(await reload.evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(36, 35, 31)');
        }
        if (process.env.BC_GARAGE_SCREENSHOT && native && language === 'fr' && height === 720) {
            await page.screenshot({path: process.env.BC_GARAGE_SCREENSHOT});
        }
        await page.evaluate(() => update({scope: 'B', automatic: true, status: 'Ready to choose'}));
        await page.waitForFunction(() => document.querySelector('.BattleConquestGarage_status').textContent === 'Ready to choose');
        assert.equal(await card.locator('.BattleConquestGarage_choose').isEnabled(), true, 'a sole active objective must not lock manual choices');
        await card.locator('.BattleConquestGarage_choose').click();
        await page.getByRole('option', {name: 'Finished challenge — settled'}).click();
        assert.equal(await page.evaluate(() => lastAction().selection), 'session:2');
        await page.evaluate(() => update({selected: {key: 'session:2', title: 'Finished challenge'}, automatic: false,
            criteria: [{label: 'Final damage', target: 100, values: {official: '75', estimate: 'Unavailable'}}]}));
        await page.waitForFunction(() => document.querySelector('.BattleConquestGarage_choose').textContent === 'Finished challenge');
        assert.match(await card.textContent(), /75/);
        for (const patch of [{busy: true}, {busy: false, blocked: true}]) {
            await page.evaluate(patch => update(patch), patch);
            await page.waitForFunction(([button, busy]) => button.disabled === busy
                && document.querySelector('.BattleConquestGarage_choose').disabled,
                [await reload.elementHandle(), patch.busy]);
            assert.equal(await card.locator('.BattleConquestGarage_choose').isDisabled(), true);
            assert.equal(await card.locator('.BattleConquestGarage_choose .BattleConquestGarage_buttonText')
                .evaluate(el => getComputedStyle(el).color), 'rgb(140, 137, 129)');
            if (patch.busy) {
                assert.equal(await reload.isDisabled(), true);
                const before = await page.evaluate(() => commands.filter(item => item.action === 'reload').length);
                await reload.evaluate(el => el.click());
                // Gameface buttons do not provide all native browser behaviour.
                await reload.dispatchEvent('click');
                assert.equal(await page.evaluate(() => commands.filter(item => item.action === 'reload').length), before);
            }
        }
        await page.evaluate(() => update({blocked: false}));
        // Consume the last visible snapshot before closing, or it can reopen the card.
        await page.waitForFunction(() => !document.querySelector('.BattleConquestGarage_choose').disabled);
        await card.getByRole('button', {name: language === 'fr' ? 'Fermer' : 'Close', exact: true}).click();
        assert.deepEqual(await page.evaluate(() => lastAction()), {action: 'close', selection: '', scope: 'B'});
        assert.equal(await page.locator('.UnicumAccountCard').evaluate(el => el.getBoundingClientRect().top), 208);
        await page.evaluate(() => update({shown: true, status: 'Restored', automatic: false}));
        await card.waitFor({state: 'visible'});
        await page.evaluate(() => {card.stop(); clearInterval(interference);});
        assert.equal(await page.locator('.BattleConquestGarage').count(), 0);
        assert.equal(await page.locator('.UnicumAccountCard').evaluate(el => el.getBoundingClientRect().top), 208);
        assert.deepEqual(errors, []);
        scenarios++;
        await page.close();
    }
    const page = await browser.newPage();
    await page.setContent(`<style>${css}</style>`);
    await page.evaluate(script => {
        window.commands = []; window.reports = []; window.now = 2000;
        Date.now = () => window.now;
        window.setInterval = callback => {window.tick = callback; return 1;};
        window.clearInterval = () => {};
        const query = document.querySelectorAll.bind(document);
        document.querySelectorAll = selector => {
            if (selector.includes('QuestCard_base')) throw new Error('other card layout unavailable');
            return query(selector);
        };
        window.payload = {scope: 'A', shown: true, linked: false, labels: {}, choices: [], criteria: []};
        window.model = {model: {snapshot: JSON.stringify(payload), onAction: action => commands.push(action)}};
        window.card = new Function('api', script)({model, report: message => reports.push(message)});
        for (let i = 0; i < 20; i++) {window.now += 2000; tick();}
    }, script);
    assert.equal(await page.locator('.BattleConquestGarage').isVisible(), true);
    assert.equal(await page.evaluate(() => commands.filter(row => row.action === 'ready').length), 21,
        'a rendered card keeps acknowledging beyond 30 seconds even when placement fails');
    assert.equal(await page.evaluate(() => reports.length), 21, 'placement failures stay diagnostic');
    await page.evaluate(() => {
        payload.scope = 'B'; model.model.snapshot = JSON.stringify(payload); now += 2000; tick();
    });
    assert.equal(await page.evaluate(() => commands.at(-1).scope), 'B');
    const count = await page.evaluate(() => commands.length);
    await page.evaluate(() => {
        payload.shown = false; model.model.snapshot = JSON.stringify(payload); now += 2000; tick();
    });
    assert.equal(await page.evaluate(() => commands.length), count, 'a hidden card does not acknowledge rendering');
    await page.evaluate(() => {card.stop(); now += 2000; tick();});
    assert.equal(await page.evaluate(() => commands.length), count, 'a stopped card cannot acknowledge rendering');
    await page.close();
    const placementScenarios = await checkPlacement(browser, script, css);
    await checkFloor(browser, script, css);
    if (process.env.BC_UNICUM_SOURCE) await checkUnicum(browser, script, css, process.env.BC_UNICUM_SOURCE);
    console.log(`Garage card: ${scenarios} FR/EN and viewport scenarios, ${placementScenarios} coexistence scenarios plus carousel, no-room recovery and placement-failure heartbeat passed`);
} finally { await browser.close(); }
