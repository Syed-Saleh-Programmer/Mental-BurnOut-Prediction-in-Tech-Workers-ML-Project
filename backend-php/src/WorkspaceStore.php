<?php
declare(strict_types=1);

namespace Workwell;

use PDO;

/** Shared by the Apache workers. Compose mounts the temporary directory in RAM. */
final class WorkspaceStore
{
    private PDO $db;

    public function __construct(?PDO $connection = null)
    {
        if ($connection === null) {
            $dir = sys_get_temp_dir() . '/workwell';
            if (!is_dir($dir) && !@mkdir($dir, 0700) && !is_dir($dir)) {
                throw new ApiError(503, 'Temporary storage is unavailable.');
            }
            $connection = new PDO('sqlite:' . $dir . '/workspace.sqlite');
        }
        $this->db = $connection;
        $this->db->exec('PRAGMA busy_timeout=5000; PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS entries (id TEXT PRIMARY KEY, touched REAL, payload BLOB)');
        $this->db->prepare('DELETE FROM entries WHERE touched <= ?')->execute([microtime(true) - 1800]);
    }

    public function put(string $kind, array $data, ?string $replace = null): string
    {
        $id = $kind . '_' . bin2hex(random_bytes(20));
        $blob = gzcompress(json_encode($data, JSON_THROW_ON_ERROR), 1);
        $this->db->beginTransaction();
        try {
            if ($replace !== null && !$this->delete($replace)) {
                throw self::expired();
            }
            $query = $this->db->prepare('INSERT INTO entries VALUES (?, ?, ?)');
            $query->bindValue(1, $id);
            $query->bindValue(2, microtime(true));
            $query->bindValue(3, $blob, PDO::PARAM_LOB);
            $query->execute();
            $this->db->exec('DELETE FROM entries WHERE id IN
                (SELECT id FROM entries ORDER BY touched DESC, rowid DESC LIMIT -1 OFFSET 12)');
            $this->db->commit();
        } catch (\Throwable $error) {
            $this->db->rollBack();
            throw $error;
        }
        return $id;
    }

    public function updateDraft(string $id, array $draft): void
    {
        $query = $this->db->prepare('UPDATE entries SET payload = ? WHERE id = ?');
        $query->bindValue(1, gzcompress(json_encode($draft, JSON_THROW_ON_ERROR), 1), PDO::PARAM_LOB);
        $query->bindValue(2, $id);
        $query->execute();
        if (!$query->rowCount()) {
            throw self::expired();
        }
    }

    private static function expired(): ApiError
    {
        return new ApiError(410, 'This temporary workspace has expired or was cleared. Upload your file again.');
    }

    public function get(string $kind, string $id): array
    {
        if (!str_starts_with($id, $kind . '_')) {
            throw self::expired();
        }
        $query = $this->db->prepare('UPDATE entries SET touched = ? WHERE id = ? RETURNING payload');
        $query->execute([microtime(true), $id]);
        $blob = $query->fetchColumn();
        if ($blob === false) {
            throw self::expired();
        }
        $query->closeCursor();
        return json_decode(gzuncompress($blob), true, flags: JSON_THROW_ON_ERROR);
    }

    public function delete(string $id): bool
    {
        $query = $this->db->prepare('DELETE FROM entries WHERE id = ?');
        $query->execute([$id]);
        return $query->rowCount() > 0;
    }
}
