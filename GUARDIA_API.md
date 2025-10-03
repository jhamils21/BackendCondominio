
## 📘 Especificación Integral Cliente Flutter – Rol Guardia

> Base URL: `/api/`  
> Autenticación: JWT (`/api/token/`, `/api/token/refresh/`)  
> Todas las rutas requieren `Authorization: Bearer <access_token>` salvo login.

---

## 1. Alcance del Rol Guardia

El guardia SOLO:
- Inicia sesión y refresca token.
- Escanea: placas, documentos visitante, códigos QR (vehículo, visita, reservas anfitrión/invitados cuando esté listo).
- Marca salidas.
- Consulta últimos registros recientes (monitor).
- Puede usar OCR de apoyo (placa, documento, QR).
- No crea/edita entidades de propietarios, visitas, reservas, etc.

Fuera de alcance: administración, pagos, creación de visitas, reservas, propietarios.

---

## 2. Endpoints Autenticación

### Login
POST `/api/token/`
Body:
```json
{ "username": "guardia1", "password": "*******" }
```
Response:
```json
{ "refresh": "<refresh_token>", "access": "<access_token>" }
```

### Refresh
POST `/api/token/refresh/`
```json
{ "refresh": "<refresh_token>" }
```
Response:
```json
{ "access": "<new_access_token>" }
```

Errores:
- 401 credenciales inválidas
- 401 refresh token expirado

---

## 3. OCR de Apoyo (No registra accesos)

| Acción | Método | Endpoint | Body (multipart campo `imagen`) | Respuesta `200` |
|--------|--------|----------|----------------------------------|-----------------|
| OCR Placa | POST | `/api/ocr/placa/` | imagen | `{ ok, type:"placa", data:{ raw, plate }, detail }` |
| OCR Documento | POST | `/api/ocr/identidad/` | imagen | `{ ok, type:"identidad", data:{ numero_documento? }, detail }` |
| OCR QR | POST | `/api/ocr/qr/` | imagen | `{ ok, type:"qr", data:{ data }, detail }` |

Errores comunes: 400 sin imagen, 500 error interno.

---

## 4. Seguridad / Flujos Principales

### 4.1 Escaneo Placa
POST `/api/seguridad/scan/placa/`

Modalidades:
1. Imagen (multipart): campo `imagen`.
2. Texto directo: JSON `{ "placa": "ABC123" }`.

Responses:
- 200 éxito:
```json
{
  "ok": true,
  "action": "entrada",
  "tipo": "vehiculo",
  "registro": { ...RegistroVisita }
}
```
- 404 vehículo no registrado
- 403 vehículo inactivo
- 429 escaneo en <120s
- 400 falta placa

### 4.2 Escaneo Visitante
POST `/api/seguridad/scan/visitante/`
Body:
- Imagen (campo `imagen`) o
- JSON `{ "documento": "12345678" }`
Reglas:
- Debe existir `Visita` activa (`activa=true` y fecha hoy +/- 1 día).
- `ya_ingreso` evita segundo acceso.
- Throttling 120s.

Responses:
- 200 `{ ok, action:"entrada", tipo:"visitante", registro }`
- 404 no existe visita activa
- 409 visitante ya ingresó
- 429 escaneo rápido repetido
- 400 sin documento

### 4.3 Escaneo QR (Lógica prevista)
POST `/api/seguridad/scan/qr/`
Body:
- Imagen (campo `imagen`) → decodifica
- JSON `{ "codigo": "..." }`

Formato aceptado (prefijos):
- Vehículo: `VEH:<TOKEN_INTERNO>` (internamente se compara con `vehiculo.qr_data`)
- Visita: `VIS:<ID|TOKEN>` (liga a visita)
- Reserva anfitrión: `RES:<ID_RESERVA>:HOST`
- Reserva invitado: `RES:<ID_RESERVA>:INV:<IDX>` (IDX índice invitado)
  
Estados esperados (una vez completa la lógica backend):
```json
{
  "ok": true,
  "action": "entrada",
  "tipo": "vehiculo|visitante|anfitrion_reserva|invitado_reserva",
  "registro": { ... }
}
```
Errores: 400 ilegible, 404 no encontrado, 403 inactivo, 409 ya ingresó / duplicado, 429 throttling.

(Actualmente la parte de RES:* puede estar pendiente; la app debe manejar estado “pendiente backend” si recibe 500/501 personalizado).

### 4.4 Marcar Salida
PATCH `/api/seguridad/salida/{id}/`
Body: `{}` (o vacío)

Responses:
- 200 `{ ok, action:"salida", registro }`
- 400 ya tenía salida
- 404 inexistente

### 4.5 Listado Recientes
GET `/api/seguridad/registros/recientes/?limit=30`
Limits: 1..100 (default 30)
Response:
```json
{
  "ok": true,
  "count": 5,
  "registros": [ { ...RegistroVisita }, ... ]
}
```

---

## 5. Modelo `RegistroVisita` (Vista Guardia)

```json
{
  "id": 12,
  "tipo_acceso": "vehiculo|visitante|invitado_reserva|anfitrion_reserva",
  "hora_entrada": "2025-09-22T14:01:22.123456Z",
  "hora_salida": null,
  "codigo_qr_escaneado": "PLACA:ABC123|VIS:...|RES:...",
  "vehiculo": "ABC123",
  "visita": 8,
  "reserva": 4
}
```

Notas:
- Solo uno de `vehiculo`, `visita`, `reserva` tendrá valor según tipo.
- `hora_salida` null = aún dentro.
- Orden en listados: más reciente primero.

---

## 6. Errores y Significado (Resumen Clave)

| HTTP | Causa | Acción UI |
|------|-------|-----------|
| 200 | Éxito | Mostrar verde + datos |
| 400 | Falta campo / formato | Mostrar mensaje reintentar |
| 401 | Token inválido/expirado | Renovar o relogin |
| 403 | Usuario no guardia / entidad inactiva | Bloquear y avisar |
| 404 | No encontrado | Mostrar rojo / posible alta manual (futuro) |
| 409 | Conflicto (ya ingresó) | Info/amarillo |
| 429 | Throttling 120s | Temporizador UI |
| 500 | Error interno | Reintentar |
| 502–504 | Red / servidor | Reintentos exponenciales |

---

## 7. Flujos de UI (State Machines Simplificados)

### 7.1 Escaneo Placa
States:
IDLE → CAPTURANDO_IMAGEN → (OCR_OPCIONAL) → ESPERANDO_API → RESULT_OK | ERROR
Transiciones de retry: ERROR → CAPTURANDO_IMAGEN o IDLE.

### 7.2 Escaneo Visitante
Similar a placa, pero OCR documento.

### 7.3 Escaneo QR
IDLE → CAPTURANDO → DECODIFICANDO → ESPERANDO_API → RESULT_OK | ERROR (si backend aún no implementa RES.* puede retornar genérico).

### 7.4 Marcar Salida
LISTADO → PATCHING → LISTADO_ACTUALIZADO | ERROR

---

## 8. Estrategia de Almacenamiento Local

Claves sugeridas (Secure Storage / SharedPrefs):
- `auth.accessToken`
- `auth.refreshToken`
- `guardia.lastSync` (ISO8601)
- Cache JSON lista registros recientes: `registros.cache` (array)
- Flags UI: `settings.autoRefresh` (bool)

Retención:
- Registros cache: último fetch (sobrescribe completo).
- No persistir imágenes.

---

## 9. Modelo de Datos propuesto en Dart

```dart
class RegistroVisita {
  final int id;
  final String tipoAcceso; // vehiculo|visitante|invitado_reserva|anfitrion_reserva
  final DateTime horaEntrada;
  final DateTime? horaSalida;
  final String codigoQrEscaneado;
  final String? vehiculo; // placa
  final int? visita;
  final int? reserva;

  RegistroVisita({
    required this.id,
    required this.tipoAcceso,
    required this.horaEntrada,
    this.horaSalida,
    required this.codigoQrEscaneado,
    this.vehiculo,
    this.visita,
    this.reserva,
  });

  factory RegistroVisita.fromJson(Map<String, dynamic> j) => RegistroVisita(
    id: j['id'],
    tipoAcceso: j['tipo_acceso'],
    horaEntrada: DateTime.parse(j['hora_entrada']),
    horaSalida: j['hora_salida'] != null ? DateTime.parse(j['hora_salida']) : null,
    codigoQrEscaneado: j['codigo_qr_escaneado'],
    vehiculo: j['vehiculo'],
    visita: j['visita'],
    reserva: j['reserva'],
  );

  Map<String, dynamic> toJson() => {
    'id': id,
    'tipo_acceso': tipoAcceso,
    'hora_entrada': horaEntrada.toIso8601String(),
    'hora_salida': horaSalida?.toIso8601String(),
    'codigo_qr_escaneado': codigoQrEscaneado,
    'vehiculo': vehiculo,
    'visita': visita,
    'reserva': reserva,
  };
}
```

Auth tokens:

```dart
class AuthTokens {
  final String access;
  final String refresh;
  AuthTokens({required this.access, required this.refresh});

  factory AuthTokens.fromJson(Map<String,dynamic> j) =>
      AuthTokens(access: j['access'], refresh: j['refresh']);
}
```

---

## 10. Cliente HTTP (Esqueleto)

Recomendado: `dio` o `http`. Ejemplo simple con `http`:

```dart
class ApiClient {
  final String baseUrl;
  String? _access;
  String? _refresh;

  ApiClient(this.baseUrl);

  Future<void> login(String username, String password) async {
    final r = await http.post(
      Uri.parse('$baseUrl/api/token/'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'username': username, 'password': password}),
    );
    _handle(r);
    final data = jsonDecode(r.body);
    _access = data['access'];
    _refresh = data['refresh'];
  }

  Future<void> refresh() async {
    final r = await http.post(
      Uri.parse('$baseUrl/api/token/refresh/'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'refresh': _refresh}),
    );
    if (r.statusCode == 200) {
      _access = jsonDecode(r.body)['access'];
    } else {
      throw Exception('Refresh failed');
    }
  }

  Future<RegistroVisita> scanPlaca({File? imagen, String? placa}) async {
    http.Response r;
    if (imagen != null) {
      final req = http.MultipartRequest('POST', Uri.parse('$baseUrl/api/seguridad/scan/placa/'));
      req.headers['Authorization'] = 'Bearer $_access';
      req.files.add(await http.MultipartFile.fromPath('imagen', imagen.path));
      r = await http.Response.fromStream(await req.send());
    } else {
      r = await http.post(
        Uri.parse('$baseUrl/api/seguridad/scan/placa/'),
        headers: _authJson(),
        body: jsonEncode({'placa': placa}),
      );
    }
    _handle(r);
    return RegistroVisita.fromJson(jsonDecode(r.body)['registro']);
  }

  Future<List<RegistroVisita>> recientes({int limit = 30}) async {
    final r = await http.get(
      Uri.parse('$baseUrl/api/seguridad/registros/recientes/?limit=$limit'),
      headers: _authHeaders(),
    );
    _handle(r);
    final data = jsonDecode(r.body);
    return (data['registros'] as List)
        .map((e) => RegistroVisita.fromJson(e))
        .toList();
  }

  Future<RegistroVisita> marcarSalida(int id) async {
    final r = await http.patch(
      Uri.parse('$baseUrl/api/seguridad/salida/$id/'),
      headers: _authJson(),
      body: '{}',
    );
    _handle(r);
    return RegistroVisita.fromJson(jsonDecode(r.body)['registro']);
  }

  Map<String,String> _authHeaders() => {'Authorization': 'Bearer $_access'};
  Map<String,String> _authJson() => {
    'Authorization': 'Bearer $_access',
    'Content-Type': 'application/json'
  };

  void _handle(http.Response r) {
    if (r.statusCode == 401) throw AuthException('Unauthorized');
    if (r.statusCode >= 400 && r.statusCode < 600) {
      final body = r.body.isNotEmpty ? r.body : '{}';
      try {
        final data = jsonDecode(body);
        throw ApiException(r.statusCode, data['detail'] ?? 'Error');
      } catch (_) {
        throw ApiException(r.statusCode, 'Error HTTP ${r.statusCode}');
      }
    }
  }
}

class ApiException implements Exception {
  final int status;
  final String message;
  ApiException(this.status, this.message);
}

class AuthException extends ApiException {
  AuthException(String msg) : super(401, msg);
}
```

---

## 11. Arquitectura Sugerida Flutter

Capas:
- data/
  - api_client.dart
  - models/ (registro_visita.dart, tokens.dart)
  - repositories/ (security_repository.dart)
- domain/
  - entities (si se requiere abstracción)
  - usecases (opcional)
- presentation/
  - state/ (Bloc / Riverpod / Provider)
  - screens/
    - login_screen.dart
    - dashboard_screen.dart
    - scan_placa_screen.dart
    - scan_visitante_screen.dart
    - scan_qr_screen.dart
    - registros_recientes_screen.dart
    - salida_dialog.dart
- widgets/
  - registro_card.dart
  - loading_overlay.dart
  - error_banner.dart

Estado recomendado: Riverpod o Bloc.  
Reintentos: usar exponencial para 500/timeout.

---

## 12. Dependencias Recomendadas

| Propósito | Paquete |
|-----------|---------|
| HTTP | http o dio |
| Almacenamiento seguro | flutter_secure_storage |
| Cámara | camera / image_picker |
| QR | qr_code_scanner o mobile_scanner |
| OCR local (opcional) | tesseract_ocr (si offline) |
| Estado | riverpod / flutter_bloc |
| Logging | logger |
| Manejo JSON | json_serializable (opcional) |

---

## 13. Caso de Uso: Flujo Completo Guardia (Placa con fallback)

1. Captura imagen → intenta OCR `/api/ocr/placa/`.
2. Muestra sugerencia editable.
3. Envía escaneo `/api/seguridad/scan/placa/`.
4. Si 429 → mostrar contador 10s y re-habilitar botón.
5. En éxito → insertar/actualizar registro en lista local (al inicio).
6. Sincronizar cada 30–60s `registros/recientes/` si pantalla activa.

---

## 14. Estrategia de Sincronización

- Pull inicial login.
- Pull periódico (timer 30s) si app en foreground y pantalla principal abierta.
- On scan éxito: no esperar sincronización para mostrar.
- Si fallo de red → reintentos con backoff (3, 5, 10s).

---

## 15. Mapeo de Colores UI (Sugerido)

| tipo_acceso | Color primario |
|-------------|----------------|
| vehiculo | Azul (#1976D2) |
| visitante | Verde (#2E7D32) |
| anfitrion_reserva | Morado (#6A1B9A) |
| invitado_reserva | Naranja (#EF6C00) |

Estados (hora_salida != null) → atenuar (opacity 0.5) o ícono salida.

---

## 16. Testing (Checklist Automatizable)

| Test | Descripción |
|------|-------------|
| login_ok | Credenciales válidas retornan tokens |
| login_fail | Credenciales inválidas 401 |
| refresh_ok | Refresh válido genera nuevo access |
| scan_placa_text_ok | Retorna registro y campos básicos |
| scan_placa_404 | Placa inexistente |
| scan_placa_429 | Doble escaneo <120s |
| scan_visitante_409 | Visitante ya ingresó |
| salida_ok | Marca hora_salida |
| recientes_limit | Respeta límite custom |
| offline_cache | Usa cache sin red |
| retry_logic | Reintentos ante 500 (hasta N) |

---

## 17. Estrategia de Manejo de QR (Proyectado)

Mientras la lógica completa de reservas no esté finalizada:
- Si recibe prefijo desconocido → mostrar mensaje “Formato QR no soportado aún”.
- Implementar interfaz extendible:
```dart
enum QrType { vehiculo, visitante, anfitrionReserva, invitadoReserva, desconocido }
```
Detectar por regex:
- `^VEH:` → vehiculo
- `^VIS:` → visitante
- `^RES:\d+:HOST$` → anfitrión
- `^RES:\d+:INV:\d+$` → invitado

---

## 18. Estrategia de Recuperación de Sesión

1. Al iniciar app:
   - Leer tokens almacenados.
   - Intentar ping (`/api/seguridad/registros/recientes/?limit=1`).
   - Si 401 → intentar refresh.
   - Si refresh falla → redirigir login.
2. Guardar hora de último refresh para renovar proactivamente (ej. cada 10–12 min si expira en 15).

---

## 19. Ejemplos de Respuestas

### Éxito placa
```json
{
  "ok": true,
  "action": "entrada",
  "tipo": "vehiculo",
  "registro": {
    "id": 77,
    "tipo_acceso": "vehiculo",
    "hora_entrada": "2025-09-22T15:01:11.522Z",
    "hora_salida": null,
    "codigo_qr_escaneado": "PLACA:ABC123",
    "vehiculo": "ABC123",
    "visita": null,
    "reserva": null
  }
}
```

### Throttling
```json
{
  "ok": false,
  "detail": "Escaneo reciente de este vehículo (espera unos segundos)",
  "registro": { ...último registro... }
}
```

### Visitante ya ingresó
```json
{
  "ok": false,
  "detail": "El visitante ya ingresó anteriormente"
}
```

---

## 20. Recomendaciones UX

- Botón grande “Escanear Placa” / “Escanear Documento” / “Escanear QR”.
- Snackbar para warnings (409, 429).
- Dialog modal para 403 (bloqueo).
- Modo oscuro (colores definidos con adecuación WCAG).
- Indicador latencia (opcional) en footer (última sync).

---

## 21. Seguridad

- Nunca loggear tokens en consola.
- Limpiar imágenes temporales tras upload.
- Manejar cámara con permisos runtime.
- Validar que no se mande escaneo sin token.

---

## 22. Extensibilidad Futura

| Feature | Impacto |
|---------|---------|
| WebSocket registros | Reemplaza polling |
| Push salida | Nuevo endpoint notificación |
| Reserva QR completa | Extender parser + UI |
| Filtros registros (fecha/tipo) | Endpoint futuro con query params |

---

## 23. Convenciones de Código (Sugeridas)

- Nombres archivos snake_case.
- Clases Dart PascalCase.
- Métodos async con sufijo claro (ej. `fetchRecientes`).
- Estados: usar sealed classes (Dart 3) o union pattern (freezed).

---

## 24. Pseudocódigo Resumido Escaneo Genérico

```dart
Future<void> flujoEscaneo({
  required TipoScan tipo,
  File? imagen,
  String? manual,
}) async {
  emit(ScanState.cargando());
  try {
    final registro = switch(tipo) {
      TipoScan.placa => await repo.scanPlaca(imagen: imagen, placa: manual),
      TipoScan.visitante => await repo.scanVisitante(imagen: imagen, documento: manual),
      TipoScan.qr => await repo.scanQr(imagen: imagen, codigo: manual),
    };
    cache.insertFirst(registro);
    emit(ScanState.exito(registro));
  } on ApiException catch (e) {
    if (e.status == 429) emit(ScanState.throttled(e.message));
    else emit(ScanState.error(e.message));
  } catch (e) {
    emit(ScanState.error('Error inesperado'));
  }
}
```

---

## 25. Checklist Final para la IA Generadora

- [ ] Implementar AuthService (login + refresh + persistencia)
- [ ] Guardar tokens en secure storage
- [ ] ApiClient con interceptores de retry refresh
- [ ] Repositorio seguridad (scanPlaca, scanVisitante, scanQr, marcarSalida, recientes)
- [ ] Estados Riverpod/Bloc para cada flujo
- [ ] Pantallas: login, dashboard, scanner genérico, lista registros, detalle registro (opcional)
- [ ] OCR helpers (usar backend, no local obligatorio)
- [ ] Cache registros JSON persistente
- [ ] Mapeo colores por tipo_acceso
- [ ] Temporizador throttling visible
- [ ] Manejo 401 -> refresh -> retry original
- [ ] Pruebas unitarias ApiClient (mock http)
- [ ] Pruebas widget (login + escaneo éxito/error)
- [ ] Linter configurado
- [ ] README de guardia (uso rápido)

---

## 26. Glosario Rápido

| Término | Significado |
|---------|-------------|
| Throttling | Bloqueo temporal de escaneo repetido |
| Registro | Instancia de `RegistroVisita` |
| ya_ingreso | Flag en Visitante que evita duplicado |
| OCR | Reconocimiento óptico (texto / placa) |
| QR | Código bidimensional decodificado |

---

## 27. Ejemplo de Archivo .env (Flutter - flavors)

```
API_BASE_URL=https://midominio.com
LOG_LEVEL=info
```

Carga en Dart (ej. paquete `flutter_dotenv`).

---

## 28. Estrategia de Logs

- Nivel debug: request path + status code (sin body tokens).
- Nivel error: status != 2xx con `detail`.
- Métricas internas: conteo de escaneos por sesión.

---

## 29. Manejo de Tiempo

Sincronizar reloj: usar timestamps del servidor (hora_entrada) para mostrar, no `DateTime.now()` local para precisión y orden.

---

## 30. Resumen Cero Ambigüedad

El guardia:
1. Autentica.
2. Escanea (3 tipos) → crea registros.
3. Marca salidas.
4. Consulta recientes y presenta estados.
5. Usa OCR endpoints solo como ayuda previa (no obligatorios).
6. Maneja errores según tabla.
7. Puede operar offline mostrando cache (sin registrar acciones nuevas offline — no hay endpoint offline).

---

