import starlight from '@astrojs/starlight';
import { defineConfig } from 'astro/config';

// Published to GitHub Pages under /ha-local-health/ by .github/workflows/pages.yaml.
export default defineConfig({
  site: 'https://cedhuf.github.io',
  base: '/ha-local-health',
  integrations: [
    starlight({
      title: 'Local Health',
      description:
        'Health readings from your devices, apps and Apple Health, kept in Home Assistant for good. One page per person. No cloud.',
      logo: { src: './public/assets/icon.png', alt: 'Local Health' },
      favicon: '/assets/icon.png',
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/cedhuf/ha-local-health' }],
      editLink: { baseUrl: 'https://github.com/cedhuf/ha-local-health/edit/main/docs/' },
      customCss: ['./src/styles/custom.css'],
      // Self-hosted Umami: no cookie and no personal data, so no consent banner.
      head: [
        { tag: 'meta', attrs: { property: 'og:image', content: 'https://cedhuf.github.io/ha-local-health/assets/og.png' } },
        { tag: 'meta', attrs: { property: 'og:image:width', content: '1280' } },
        { tag: 'meta', attrs: { property: 'og:image:height', content: '640' } },
        { tag: 'meta', attrs: { name: 'twitter:card', content: 'summary_large_image' } },
        {
          tag: 'script',
          attrs: { defer: true, src: 'https://audience.thehuf.uk/script.js', 'data-website-id': '6f3d2ca5-ddc2-40da-9ed1-60195b4112f2' },
        },
      ],
      components: { Header: './src/components/Header.astro', Hero: './src/components/Hero.astro' },
      sidebar: [
        { label: 'Start', items: ['getting-started'] },
        { label: 'Guides', items: ['guides/data', 'guides/trends', 'guides/apple-health-shortcuts'] },
        { label: 'Sources', items: [{ autogenerate: { directory: 'sources' } }] },
        { label: 'Devices', items: ['devices/irt6575', 'devices/bua6350', 'devices/fi2319lb-c', 'devices/scope-policy'] },
      ],
    }),
  ],
});
