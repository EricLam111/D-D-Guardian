import { expect, test } from '@playwright/test'

test('D&D Guardian 5大黄金案件端到端全链路验收', async ({ page }) => {
  await page.goto('/')

  // View 1: Radar & Pre-Pull Arbitrage ($1,420.00) + Live Portal Evidence Lock
  await expect(page.getByTestId('kpi-prepull-usd')).toHaveText('$1420.00')
  await page.getByTestId('radar-row-ONEU9044128').click()
  await expect(page.getByTestId('prepull-arbitrage-card')).toContainText('$1420.00')

  await page.getByTestId('btn-lock-evidence').click()
  await expect(page.getByTestId('lock-success-toast')).toContainText('SNAP-LIVE-')

  // View 2: Waterfall Audit & Dual-Timeline Diff
  await page.getByRole('button', { name: /账单瀑布审计与双时间轴/ }).click()

  // Case #1: $4,950 FMC 38-day kill-switch
  await expect(page.getByTestId('stage1-banner')).toContainText('38 天')
  await expect(page.getByTestId('split-undisputed')).toHaveText('USD 0.00')
  await expect(page.getByTestId('split-upstream')).toHaveText('USD 4950.00')

  // Case #2: 12-day Cure Window + Dual Timeline click -> Spatial Anchor Citation
  await page.getByTestId('case-pill-CASE-2026-NY-002').click()
  await expect(page.getByTestId('stage1-banner')).toContainText('补正窗口剩余 12 天')
  await expect(page.getByTestId('split-upstream')).toHaveText('USD 3400.00')
  await page.getByTestId('timeline-day-2026-10-27').click()
  await expect(page.getByTestId('active-anchor-citation')).toContainText('0 PICKUP APPOINTMENTS AVAILABLE')

  // Case #3: EUR Service Contract override & partial undisputed payable
  await page.getByTestId('case-pill-CASE-2026-RTM-003').click()
  await expect(page.getByTestId('split-undisputed')).toHaveText('EUR 1200.00')
  await expect(page.getByTestId('split-upstream')).toHaveText('EUR 4400.00')

  // View 3: Human Approval Gate & Credit Note Resolution
  await page.getByRole('button', { name: /人工复核门禁与核销中心/ }).click()

  // Case #1: Approve Gate -> Resolve Credit Note CN-MAEU-8801 ($4,950.00)
  await page.getByTestId('gate-case-pill-CASE-2026-LA-001').click()
  await page.getByTestId('btn-open-approval-gate').click()
  await page.getByTestId('btn-confirm-gate-signoff').click()
  await expect(page.getByTestId('gate-case-status')).toHaveText('DISPUTED')

  await page.getByTestId('input-credit-note-no').fill('CN-MAEU-8801')
  await page.getByTestId('btn-resolve-credit-note').click()
  await expect(page.getByTestId('gate-case-status')).toHaveText('RESOLVED_CREDIT_NOTE')
  await expect(page.getByTestId('kpi-realized-usd')).toHaveText('$4950.00')

  // Case #2: Concurrent Gray Zone toggle ($3,400 -> $4,000)
  await page.getByTestId('gate-case-pill-CASE-2026-NY-002').click()
  await expect(page.getByTestId('gate-upstream-amt')).toHaveText('USD 3400.00')
  await page.getByTestId('toggle-concurrent-gray').check()
  await expect(page.getByTestId('gate-upstream-amt')).toHaveText('USD 4000.00')

  // Case #5: Compliant guard blocks upstream appeal
  await page.getByTestId('gate-case-pill-CASE-2026-HKG-005').click()
  await expect(page.getByTestId('zero-dispute-guard-banner')).toBeVisible()
  await expect(page.getByTestId('downstream-dossier-preview')).toContainText('HKD 14400.00')

  // SHA-256 Tamper Check Modal: VALID -> Simulate 1-byte tamper -> TAMPER_DETECTED
  await page.getByRole('button', { name: /SHA-256 锁证验真/ }).click()
  await expect(page.getByTestId('tamper-status-banner')).toContainText('VALID')
  await page.getByRole('button', { name: /模拟篡改历史锁证 1 字节/ }).click()
  await expect(page.getByTestId('tamper-status-banner')).toContainText('TAMPER_DETECTED')
})
