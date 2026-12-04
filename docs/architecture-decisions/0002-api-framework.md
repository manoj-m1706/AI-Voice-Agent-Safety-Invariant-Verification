# ADR-0002: API Framework: FastAPI

**Date**: 2026-12-04
**Status**: accepted
**Deciders**: Principal Architect, Senior Python Engineer

## Context

VoiceGuard needs a REST API for:
- Call ingestion (multipart audio upload + metadata)
- Status polling and report retrieval
- Tenant management (admin)
- Policy management
- Dashboard/analytics queries

Requirements: async support, automatic OpenAPI generation, request validation, high performance.

## Decision

Use **FastAPI** (with Starlette + Pydantic v2) as the API framework for all HTTP endpoints.

## Alternatives Considered

### Alternative 1: Flask
- **Pros**: Mature, large ecosystem, simple
- **Cons**: No native async, manual OpenAPI, slower, no built-in validation

### Alternative 2: Django REST Framework
- **Pros**: Batteries included, admin interface, ORM
- **Cons**: Heavy, synchronous by default, overkill for API-only service

### Alternative 3: Starlette (raw)
- **Pros**: Minimal, fast, full control
- **Cons**: No validation, no OpenAPI, more boilerplate

### Alternative 4: aiohttp
- **Pros**: Fast, async-native
- **Cons**: Manual validation, no OpenAPI, less developer-friendly

## Consequences

### Positive
- Native async/await supports high concurrency for ingestion
- Pydantic v2 provides 10-50x faster validation + automatic OpenAPI 3.1
- Dependency injection for clean architecture (database, cache, queue clients)
- Excellent test client for integration testing
- Built-in WebSocket support for future real-time features

### Negative
- Learning curve for developers new to async Python
- Middleware ecosystem smaller than Flask/Django

### Risks
- **Risk**: FastAPI breaking changes between minor versions
- **Mitigation**: Pin to specific version (0.109.x), test thoroughly on upgrades