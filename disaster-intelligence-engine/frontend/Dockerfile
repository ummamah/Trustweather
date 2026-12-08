FROM node:22-slim

WORKDIR /app

# Copy manifests first so `npm install` is cached and only re-runs when deps
# actually change, not on every source edit.
COPY package.json ./
RUN npm install

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]
