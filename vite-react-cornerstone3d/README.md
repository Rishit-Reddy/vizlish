# React + Vite + Cornerstone3D

This package provides the Cornerstone3D viewer used by the Vizlish medical
imaging example. It can also run as a standalone demo with the bundled
synthetic NIfTI volumes.

## Standalone demo

Install dependencies and start the Vite development server:

```bash
npm install --legacy-peer-deps
npm run dev
```

Open <http://localhost:5173/> in a browser. The standalone entry point loads
`public/hippo_shifted.nii` as the base volume and
`public/multi_region_mask.nii` as the segmentation mask.

The exported `App` component remains compatible with the Streamlit component
wrapper in `src/App.tsx`; `src/main.tsx` supplies demo props only for direct
browser development.
