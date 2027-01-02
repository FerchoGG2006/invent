# Ronda · Panel móvil

El [panel de Expo Hosting](https://ronda-panel.expo.app/) usa correo y contraseña de Supabase Auth. El selector muestra únicamente los negocios autorizados para esa cuenta en `private.panel_accesos`. La cuenta de Windows se administra por separado. La demostración usa datos ficticios.

La función `mis_paneles` permite consultar los resúmenes sin entregar las claves de los equipos. Para una caja remota, el administrador comparte las ventas y el resumen móvil desde **Panel móvil** y el titular confirma la frase en el PC autorizado. El resumen muestra 30 días de indicadores y las últimas 60 líneas de venta. El historial de ventas por fecha y turno permanece disponible en el visor de escritorio. Los enlaces temporales siguen siendo opcionales.

## Publicar en Expo Hosting

Desde esta carpeta, con la cuenta autorizada en Expo, usa PowerShell para generar el sitio estático en la raíz del dominio y publicar únicamente `out`.

```powershell
npm ci
npm run lint
$env:RONDA_HOSTING = "expo"
npm run build
npx eas-cli@28.5.0 deploy --prod --export-dir out --no-source-maps
Remove-Item Env:RONDA_HOSTING
```

Sin esa variable, el proyecto se compila con la ruta `/invent` de GitHub Pages. La configuración de Expo se guarda en `app.json`. No incluyas enlaces privados, archivos de la caja ni claves de servicio en la compilación.

This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
