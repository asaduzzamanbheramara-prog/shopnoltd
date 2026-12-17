import { test, expect } from '@playwright/test'

const baseURL = (process.env.SHOPNOLTD_BASE_URL || 'https://shopnoltd.dpdns.org').replace(/\/$/, '')

const profiles = [
  {
    path: '/profile/interior-business',
    slug: 'interior-business',
    heading: 'Shopno Interior Design & Decoration',
    title: /Shopno Interior Design & Decoration/i,
  },
  {
    path: '/profile/data-management',
    slug: 'data-management',
    heading: 'Md. Asaduzzaman',
    title: /Md\. Asaduzzaman.*Data Management Profile/i,
  },
]

for (const profile of profiles) {
  test(`public ${profile.slug} profile keeps its WhatsApp contact and video gallery`, async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', error => pageErrors.push(error.message))

    await page.route('**/api/v1/profile-videos/public/**', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([{
        id: `profile-video-${profile.slug}`,
        profile_slug: profile.slug,
        title: 'Verified profile video',
        description: 'Public profile video regression fixture',
        source_type: 'embed',
        embed_provider: 'youtube',
        embed_ref: 'dQw4w9WgXcQ',
      }]),
    }))

    const response = await page.goto(`${baseURL}${profile.path}`, { waitUntil: 'domcontentloaded' })
    expect(response, `${profile.path} should return a document`).not.toBeNull()
    expect(response.status(), `${profile.path} should not return an HTTP error`).toBeLessThan(400)
    await expect(page).toHaveTitle(profile.title)
    await expect(page.getByRole('heading', { name: profile.heading, exact: true })).toBeVisible()

    const whatsappLinks = page.locator('a[href^="https://wa.me/"]')
    await expect(whatsappLinks.first()).toBeVisible()
    await expect(whatsappLinks.first()).toHaveAttribute('target', '_blank')
    await expect(whatsappLinks.first()).toHaveAttribute('rel', /noopener/)

    await expect(page.getByRole('region', { name: 'Profile videos' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Verified profile video' })).toBeVisible()
    await expect(page.locator('iframe[title="Verified profile video"]')).toHaveAttribute(
      'src',
      'https://www.youtube.com/embed/dQw4w9WgXcQ',
    )

    expect(pageErrors, `${profile.path} should not throw uncaught browser errors`).toEqual([])
  })
}
