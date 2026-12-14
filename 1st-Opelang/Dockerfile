FROM node:22-alpine AS dependencies
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM dependencies AS cli-build
COPY tsconfig.cli.json ./
COPY src ./src
RUN npm run build:cli

FROM dependencies AS web-build
COPY . .
RUN npm run build

FROM nginx:stable-alpine AS web
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=web-build /app/dist /usr/share/nginx/html
EXPOSE 8080

# Keep CLI last so a plain docker build produces the script runner.
FROM node:22-alpine AS cli
WORKDIR /app
COPY package.json ./
COPY --from=cli-build /app/dist-cli ./dist-cli
USER node
WORKDIR /work
ENTRYPOINT ["node", "/app/dist-cli/cli.js"]
CMD ["--help"]
