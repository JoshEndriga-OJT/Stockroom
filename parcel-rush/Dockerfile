FROM node:24-bookworm-slim
WORKDIR /app
RUN mkdir /app/data && chown node:node /app/data
COPY --chown=node:node package.json *.mjs ./
COPY --chown=node:node public ./public
COPY --chown=node:node migrations ./migrations
COPY --chown=node:node scripts ./scripts
USER node
ENV HOST=0.0.0.0 PORT=4300 PARCEL_DB=/app/data/parcel-rush.sqlite
EXPOSE 4300
CMD ["node", "server.mjs"]
