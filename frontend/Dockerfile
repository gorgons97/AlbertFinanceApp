# ============================================================
# Stage 1: Development (usato da docker-compose.yml in sviluppo)
# ============================================================
FROM node:20-alpine AS development

WORKDIR /app

COPY package*.json ./
RUN npm install --silent --legacy-peer-deps

COPY . .

EXPOSE 3000
CMD ["npm", "start"]

# ============================================================
# Stage 2: Build statico per la produzione
# ============================================================
FROM development AS build

ARG REACT_APP_API_BASE=""
ARG REACT_APP_SUPABASE_ANON_KEY=""
ARG REACT_APP_SUPABASE_URL=""
ENV REACT_APP_API_BASE=$REACT_APP_API_BASE
ENV REACT_APP_SUPABASE_ANON_KEY=$REACT_APP_SUPABASE_ANON_KEY
ENV REACT_APP_SUPABASE_URL=$REACT_APP_SUPABASE_URL

RUN npm run build

# ============================================================
# Stage 3: Production (bundle statico servito da nginx su porta 3000)
# ============================================================
FROM nginx:alpine AS production

COPY --from=build /app/build /usr/share/nginx/html
RUN printf 'server {\n    listen 3000;\n    root /usr/share/nginx/html;\n    index index.html;\n    location / {\n        try_files $uri $uri/ /index.html;\n    }\n}\n' > /etc/nginx/conf.d/default.conf

EXPOSE 3000
CMD ["nginx", "-g", "daemon off;"]
