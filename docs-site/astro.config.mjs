// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

// https://astro.build/config
export default defineConfig({
	site: 'https://shlok-bhakta.github.io',
	base: '/3d-modeling-thingy-ios',
	publicDir: '../docs-media',
	integrations: [
		starlight({
			title: '3D Modeling Thingy',
			description: 'Install and use 3D Modeling Thingy, an independent Blender-based app for iPhone and iPad.',
			social: [
				{
					icon: 'github',
					label: 'GitHub',
					href: 'https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios',
				},
			],
			customCss: ['./src/styles/custom.css'],
			sidebar: [
				{
					label: 'Start here',
					items: [
						{ label: 'Overview', slug: 'index' },
						{ label: 'Install', slug: 'install' },
						{ label: 'Coming from desktop Blender', slug: 'what-is-different' },
						{ label: 'All the videos', slug: 'controls/video-guide' },
					],
				},
				{
					label: 'Controls',
					items: [
						{ label: 'Touch and gestures', slug: 'controls/touch' },
						{ label: 'On-screen keys', slug: 'controls/on-screen-keys' },
						{ label: 'Keyboard, mouse, and Pencil', slug: 'controls/keyboard-mouse-pencil' },
					],
				},
				{
					label: 'How do I...',
					items: [
						{ label: 'Everyday tasks', slug: 'workflow/everyday-tasks' },
						{ label: 'Files and windows', slug: 'workflow/files-and-windows' },
						{ label: 'Rendering', slug: 'workflow/rendering' },
						{ label: 'Settings worth changing', slug: 'workflow/settings' },
					],
				},
				{
					label: 'Help',
					items: [
						{ label: 'Common questions', slug: 'faq' },
						{ label: "What doesn't work", slug: 'limitations' },
					],
				},
			],
		}),
	],
});
