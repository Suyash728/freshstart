FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm install --no-audit --no-fund

COPY next.config.mjs tsconfig.json postcss.config.mjs tailwind.config.ts ./
COPY src ./src

ARG NEXT_PUBLIC_API_URL=http://localhost:8787
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}

RUN npm run build && mkdir -p .next/cache && chown -R node:node .next/cache

# Run as the image's unprivileged node user; only the Next.js cache is writable.
USER node

EXPOSE 3000

CMD ["node_modules/.bin/next", "start", "-H", "0.0.0.0", "-p", "3000"]
