<?php
declare(strict_types=1);

namespace Workwell;

final class Http
{
    public const BUILD = __DIR__ . '/../build';
    public const ROOT = __DIR__ . '/../..';

    public static function asset(string $name): array
    {
        return json_decode(file_get_contents(self::BUILD . "/$name.json"), true, flags: JSON_THROW_ON_ERROR);
    }

    public static function headers(string $path): void
    {
        header('X-Content-Type-Options: nosniff');
        header('Referrer-Policy: same-origin');
        if (str_starts_with($path, '/api/')) {
            header('Cache-Control: no-store');
        }
        $origins = array_map(fn($s) => rtrim(trim($s), '/'), explode(',', getenv('WORKWELL_ALLOWED_ORIGINS') ?: ''));
        $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
        $allowed = $origin !== '' && in_array($origin, $origins, true);
        if ($allowed) {
            header("Access-Control-Allow-Origin: $origin");
            header('Vary: Origin');
        }
        if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
            $method = $_SERVER['HTTP_ACCESS_CONTROL_REQUEST_METHOD'] ?? '';
            $headers = strtolower(trim($_SERVER['HTTP_ACCESS_CONTROL_REQUEST_HEADERS'] ?? ''));
            if (!$allowed || !in_array($method, ['GET', 'POST', 'DELETE'], true)
                || !in_array($headers, ['', 'content-type'], true)) {
                throw new ApiError(400, 'Cross-origin request denied.');
            }
            header('Access-Control-Allow-Methods: GET, POST, DELETE');
            header('Access-Control-Allow-Headers: Content-Type');
            exit;
        }
        if ((int)($_SERVER['CONTENT_LENGTH'] ?? 0) > 12 * 1024 * 1024) {
            throw new ApiError(413, 'Request too large.');
        }
    }

    public static function check(bool $ok, string $detail): void
    {
        if (!$ok) {
            throw new ApiError(422, $detail);
        }
    }

    public static function body(array $required, array $optional = []): array
    {
        try {
            $body = json_decode(file_get_contents('php://input'), false, 64, JSON_THROW_ON_ERROR);
        } catch (\JsonException) {
            throw new ApiError(422, 'Expected a valid JSON object.');
        }
        return self::fields($body, $required, $optional);
    }

    public static function fields(mixed $object, array $required, array $optional = []): array
    {
        self::check(is_object($object), 'Expected a JSON object.');
        $values = (array)$object;
        $keys = array_keys($values);
        self::check(!array_diff($required, $keys) && !array_diff($keys, $required, $optional),
            'Missing required fields or unexpected fields.');
        return $values;
    }

    public static function query(string $key, string $default = '', ?int $max = null): string
    {
        $value = $_GET[$key] ?? $default;
        self::check(is_string($value) && mb_check_encoding($value) && ($max === null || mb_strlen($value) <= $max),
            "Invalid query parameter $key.");
        return $value;
    }

    public static function pagination(array $fields, string $default): array
    {
        $page = filter_var(self::query('page', '1'), FILTER_VALIDATE_INT);
        $size = filter_var(self::query('page_size', '10'), FILTER_VALIDATE_INT);
        $sort = self::query('sort_by', $default);
        $direction = self::query('direction', 'asc');
        self::check($page >= 1 && $size >= 1 && $size <= 100 && $page <= intdiv(PHP_INT_MAX, $size),
            'Choose a positive page and a page size from 1 to 100.');
        self::check(in_array($sort, $fields, true) && in_array($direction, ['asc', 'desc'], true),
            'Invalid sort field or direction.');
        return [$page, $size, $sort, $direction, self::query('search', '', 100)];
    }

    public static function upload(array $extensions): array
    {
        $file = $_FILES['file'] ?? [];
        if (in_array($file['error'] ?? null, [UPLOAD_ERR_INI_SIZE, UPLOAD_ERR_FORM_SIZE], true)
            || ($file['size'] ?? 0) > 10 * 1024 * 1024) {
            throw new ApiError(413, 'Upload a file of 10 MB or less.');
        }
        self::check(($file['error'] ?? null) === UPLOAD_ERR_OK && is_uploaded_file($file['tmp_name']),
            'Choose a file to upload.');
        $kind = strtolower(pathinfo($file['name'], PATHINFO_EXTENSION));
        self::check(in_array($kind, $extensions, true), 'Choose a ' . implode(' or ', $extensions) . ' file.');
        return ['filename' => mb_substr($file['name'], 0, 200), 'kind' => $kind, 'path' => $file['tmp_name']];
    }

    public static function csv(iterable $rows, string $filename): never
    {
        header('Content-Type: text/csv; charset=utf-8');
        header('Content-Disposition: attachment; filename="' . $filename . '"');
        $out = fopen('php://output', 'wb');
        $first = true;
        foreach ($rows as $row) {
            if ($first) {
                fputcsv($out, array_keys($row), escape: '');
                $first = false;
            }
            $escaped = array_map(static function ($v) {
                if (is_bool($v)) {
                    return $v ? 'True' : 'False';
                }
                return is_string($v) && preg_match('/^[=+\-@\t\r\n]/', $v) ? "'" . $v : $v;
            }, $row);
            fputcsv($out, $escaped, escape: '');
        }
        exit;
    }

    public static function json(mixed $data, int $status = 200): never
    {
        $json = json_encode($data, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        http_response_code($status);
        header('Content-Type: application/json');
        echo $json;
        exit;
    }
}
