"""Font settings. Sizes are in atlas pixels."""
FONTS = {
    'turokfont': dict(name='turokfont_cn', source='fonts/bigfont.png', style='carved',
                      file='ZCOOLQingKeHuangYou-Regular.ttf', em=96, width=84, height=100, offset=-1,
                      atlas=2048, zoom=1, round=1.2, rim=1.5, soft=2.6, dark=0.36, light=0.86,
                      alias={0xa9: 42, 0xae: 36}, space=36),
    'turoksmfont': dict(name='turoksmfont_cn', source='fonts/smallfont.tga', style='flat',
                        file='ZCOOLQingKeHuangYou-Regular.ttf', em=46, width=48, height=48, offset=-3,
                        atlas=2048, zoom=2, color=(255, 255, 255), alias={0xa9: 128, 0xae: 125}),
}
