FROM node:22-bookworm-slim
WORKDIR /app
COPY javascript/package*.json ./javascript/
RUN npm ci --omit=dev --prefix javascript
COPY javascript/ ./javascript/
COPY contracts/ ./contracts/
ENV HOST=0.0.0.0
ENTRYPOINT ["node", "javascript/server.mjs"]
