import { expect, test } from '@playwright/test';

test('research compares saved model variants and follows the selected sample', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('link', { name: /Research perspective/ }).click();
  await expect(page.getByRole('heading', { name: 'Research lab' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Burnout estimate' })).toBeVisible();
  await page.getByRole('button', { name: 'Intention to leave' }).click();
  await page.getByLabel('Model', { exact: true }).selectOption('intention_linear_without_job_satisfaction_score');
  await page.getByLabel('Example', { exact: true }).selectOption('satisfaction');
  await expect(page.getByRole('heading', { name: 'Intention to leave estimate' })).toBeVisible();
  await expect(page.getByText('Full model (Logistic regression)')).toBeVisible();
  await expect(page.getByLabel('Factor', { exact: true }).locator('option[value="job_satisfaction_score"]')).toHaveCount(0);
  await page.getByLabel('Factor', { exact: true }).selectOption('manager_support_score');
  await expect(page.getByRole('region', { name: 'Manager support profile' })).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download CSV' }).click();
  expect((await download).suggestedFilename()).toContain('without_job_satisfaction_score');
  await page.reload();
  await expect(page.getByLabel('Example', { exact: true })).toHaveValue('satisfaction');
  await page.getByRole('button', { name: 'Study findings' }).click();
  await expect(page.getByRole('heading', { name: 'What the study found' })).toBeVisible();
  await page.getByText('How factors interact').click();
  await expect(page.getByRole('rowheader', { name: 'Weekly work hours and Nightly sleep' }).first()).toBeVisible();
});

test('application uses the sample and displays a grounded support plan', async ({ page }) => {
  await page.goto('/application');
  await page.getByRole('combobox', { name: 'Choose a team', exact: true }).selectOption('remote');
  await expect(page.getByText('Average burnout estimate')).toBeVisible();
  await page.getByText('See more model results').click();
  await expect(page.getByText('Without job satisfaction', { exact: true })).toHaveCount(2);
  const picker = page.getByLabel('AI model');
  const model = await picker.isVisible() ? 'openai/gpt-oss-120b' : 'openai/gpt-oss-20b';
  if (await picker.isVisible()) await picker.selectOption(model);
  const request = page.waitForRequest('**/api/workplace/recommendations');
  await page.getByRole('button', { name: 'Get support ideas' }).click();
  expect((await request).postDataJSON()).toEqual({ cohort: 'remote', model });
  await expect(page.getByText('How to check').first()).toBeVisible();
  await expect(page.getByRole('link', { name: /Personal check-in/ })).toHaveAttribute('href', '/individual');
});
