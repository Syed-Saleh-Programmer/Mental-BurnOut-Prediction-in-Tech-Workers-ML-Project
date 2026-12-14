<?php
declare(strict_types=1);

namespace Workwell;

use OpenSpout\Common\Entity\Cell\FormulaCell;
use OpenSpout\Reader\XLSX\Options;
use OpenSpout\Reader\XLSX\Reader;
use ZipArchive;

final class Table
{
    public function __construct(
        public array $headers,
        public array $rows,
        public array $sheets = [],
        public ?string $sheet = null,
    ) {}

    public static function read(array $file, ?string $sheet = null): self
    {
        if ($file['kind'] === 'csv') {
            return self::parse(self::csv($file['path']), false);
        }
        $archive = new ZipArchive();
        Http::check($archive->open($file['path'], ZipArchive::RDONLY) === true, 'Use an unencrypted .xlsx workbook.');
        $size = 0;
        for ($i = 0; $i < $archive->numFiles; $i++) {
            $size += $archive->statIndex($i)['size'];
            if ($size > 100 * 1024 * 1024) {
                throw new ApiError(413, 'This workbook expands beyond the supported size. Export one worksheet as CSV.');
            }
        }
        $archive->close();
        $options = new Options();
        $options->SHOULD_PRESERVE_EMPTY_ROWS = true;
        $reader = new Reader($options);
        try {
            $reader->open($file['path']);
            $names = [];
            $table = $firstError = null;
            foreach ($reader->getSheetIterator() as $worksheet) {
                $name = $worksheet->getName();
                $names[] = $name;
                if ($table || ($sheet !== null && $name !== $sheet)) {
                    continue;
                }
                try {
                    $table = self::parse($worksheet->getRowIterator(), true);
                    $table->sheet = $name;
                } catch (ApiError $error) {
                    $firstError ??= $error;
                }
            }
            if (!$table) {
                throw $firstError ?? new ApiError(422, 'Choose one of the available worksheets.');
            }
            $table->sheets = $names;
            return $table;
        } catch (ApiError $e) {
            throw $e;
        } catch (\Throwable) {
            throw new ApiError(422, 'This Excel file could not be read. Use an unencrypted .xlsx workbook.');
        } finally {
            $reader->close();
        }
    }

    private static function csv(string $path): \Generator
    {
        $stream = fopen($path, 'rb');
        if (fread($stream, 3) !== "\xef\xbb\xbf") {
            rewind($stream);
        }
        while (($cells = fgetcsv($stream, escape: '')) !== false) {
            Http::check(mb_check_encoding($cells, 'UTF-8'), 'Use a UTF-8 comma-separated CSV with one header row.');
            yield $cells;
        }
    }

    private static function parse(iterable $source, bool $excel): self
    {
        $rows = $headers = [];
        $line = 0;
        foreach ($source as $row) {
            ++$line;
            Http::check($line <= ($excel ? 50002 : 100000), 'Remove excess empty rows and upload again.');
            $cells = $excel ? array_map(
                fn($cell) => $cell instanceof FormulaCell ? $cell->getComputedValue() : $cell->getValue(),
                $row->getCells()
            ) : $row;
            Http::check(count($cells) <= 200, 'Use at most 200 columns.');
            if ($excel) {
                $cells = array_map(static fn($v) => match (true) {
                    $v instanceof \DateTimeInterface => $v->format('Y-m-d H:i:s'),
                    $v instanceof \DateInterval => $v->format('%H:%I:%S'),
                    is_bool($v) => $v ? 'True' : 'False',
                    default => $v,
                }, $cells);
            }
            if ($line === 1) {
                while ($excel && $cells && end($cells) === null) {
                    array_pop($cells);
                }
                foreach ($cells as $cell) {
                    $header = trim((string)$cell);
                    Http::check($header !== '' && mb_strlen($header) <= 128, 'Use named columns up to 128 characters long.');
                    $headers[] = $header;
                }
                Http::check($headers && count(array_unique(array_map('mb_strtolower', $headers))) === count($headers),
                    'Column headers must be present and unique.');
                continue;
            }
            if (!array_filter($cells, fn($v) => trim((string)$v) !== '')) {
                continue;
            }
            Http::check(count($rows) < 5000, 'Upload at most 5,000 employee rows.');
            if ($excel) {
                $cells = array_pad(array_slice($cells, 0, count($headers)), count($headers), null);
            }
            Http::check(count($cells) === count($headers), "CSV row $line has a different number of cells than its header.");
            $rows[$line] = array_combine($headers, $cells);
        }
        Http::check((bool)$rows, 'The selected file or worksheet has no employee records.');
        return new self($headers, $rows);
    }

    public function predict(Model $model): array
    {
        $columns = array_keys($model->schema['defaults']);
        $missing = array_diff($columns, $this->headers);
        $extra = array_diff($this->headers, $columns, ['job_change_intention', 'work_hours_to_sleep_ratio', 'total_mental_load']);
        Http::check(!$missing, 'Missing required columns: ' . implode(', ', $missing));
        Http::check(!$extra, 'Unexpected columns: ' . implode(', ', $extra));
        $profiles = [];
        foreach ($this->rows as $row) {
            $profiles[] = array_intersect_key($row, $model->schema['defaults']);
        }
        return $model->predict($profiles);
    }
}
