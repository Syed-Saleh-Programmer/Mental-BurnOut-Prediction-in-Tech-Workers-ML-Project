<?php
declare(strict_types=1);

// Run inside the backend container against Apache, without adding a test server.
function checkRoute(string $path, int $expected, array $options = []): array
{
    $curl = curl_init('http://127.0.0.1:8000' . $path);
    curl_setopt_array($curl, $options + [CURLOPT_RETURNTRANSFER => true, CURLOPT_HEADER => true, CURLOPT_TIMEOUT => 10]);
    $response = curl_exec($curl);
    if ($response === false || curl_getinfo($curl, CURLINFO_RESPONSE_CODE) !== $expected) {
        throw new RuntimeException("Unexpected response for $path, expected $expected.");
    }
    $split = curl_getinfo($curl, CURLINFO_HEADER_SIZE);
    return [strtolower(substr($response, 0, $split)), substr($response, $split)];
}

foreach (['curl', 'pdo_sqlite', 'zip', 'mbstring', 'zlib', 'xmlreader'] as $extension) {
    if (!extension_loaded($extension)) {
        throw new RuntimeException("Missing PHP extension $extension.");
    }
}
foreach (['/docs', '/redoc', '/openapi.json', '/api/health', '/api/hr/schema', '/api/hr/template.csv'] as $path) {
    checkRoute($path, 200);
}
foreach (['/build/model.json', '/vendor/autoload.php', '/resources/turnover_pipeline.pkl'] as $path) {
    checkRoute($path, 404);
}
foreach (['http://localhost:5173' => 200, 'https://unrelated.example.org' => 400] as $origin => $status) {
    [$headers] = checkRoute('/api/self-assessment', $status, [CURLOPT_CUSTOMREQUEST => 'OPTIONS',
        CURLOPT_HTTPHEADER => ["Origin: $origin", 'Access-Control-Request-Method: POST',
            'Access-Control-Request-Headers: content-type']]);
    if (str_contains($headers, "access-control-allow-origin: $origin") !== ($status === 200)) {
        throw new RuntimeException('CORS origin mismatch.');
    }
}
[, $data] = checkRoute('/api/research', 200);
foreach (json_decode($data, true, flags: JSON_THROW_ON_ERROR)['files'] as $file) {
    if ($file['kind'] === 'MP4') {
        [, $bytes] = checkRoute($file['url'], 206, [CURLOPT_RANGE => '0-31']);
        if (strlen($bytes) !== 32) {
            throw new RuntimeException('Video range request returned the wrong byte count.');
        }
    }
}
echo "Verified PHP extensions, documentation, resource boundaries, CORS and video ranges.\n";
